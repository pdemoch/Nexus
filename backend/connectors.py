"""Local source registration and read-only graph measurements."""

import os
from datetime import date, timedelta
from typing import Literal

import duckdb
import explorer
import httpx
import ijson
from catalog import BEGIN, now, request_params
from db import create, tx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from source_silver import path_for

router = APIRouter(prefix="/api/engineering")


class Source(BaseModel):
    report: int = Field(gt=0, le=999999)
    name: str = Field(min_length=1, max_length=80, pattern=r"^[\w .()áéíóúãç/-]+$")
    kind: Literal["day", "month", "closing", "current", "daily"]
    start: date


def probe(s):
    today = now().date()
    month = today.replace(day=1)
    day = {"month": month, "closing": month - timedelta(days=1)}.get(s.kind, today)
    if s.kind == "month" and s.start.day != 1:
        raise HTTPException(422, "Escolha o primeiro dia do mês.")
    if not s.name.strip() or s.start < BEGIN or s.start > day:
        raise HTTPException(
            422, "Confira nome e início do histórico. Use um período já disponível."
        )
    base = os.environ["GOBI_API_URL"].rstrip("/")
    if not base.startswith("https://"):
        raise HTTPException(503, "Gobi sem conexão segura.")
    try:
        with httpx.stream(
            "GET",
            f"{base}/v1/reports/{s.report}/data",
            headers={"Authorization": os.environ["GOBI_TOKEN"]},
            params=request_params(s.kind, day.isoformat()),
            timeout=30,
        ) as response:
            response.raise_for_status()
            fields = set()
            sample = []
            rows = ijson.sendable_list()
            parser = ijson.items_coro(rows, "item")
            count = 0
            for chunk in response.iter_bytes(16384):
                parser.send(chunk)
                for row in rows:
                    if not isinstance(row, dict):
                        raise TypeError
                    fields.update(row)
                    count += 1
                    if not sample:
                        sample = [(k, str(v)[:80]) for k, v in list(row.items())[:5]]
                rows.clear()
                if count >= 5:
                    break
            else:
                parser.close()
            if not fields:
                raise HTTPException(422, "Resposta vazia. A fonte não foi cadastrada.")
            if any(
                k.lower() in {"referencia", "posicao_origem", "filename"}
                for k in fields
            ):
                raise HTTPException(
                    422, "A origem contém nomes reservados pela Silver."
                )
            return {"fields": sorted(fields), "sample": sample}
    except (httpx.HTTPError, TypeError, ijson.JSONError) as exc:
        raise HTTPException(
            502, "Confira o relatório, os parâmetros e a disponibilidade da Gobi."
        ) from exc


@router.post("/sources/test")
def test_source(s: Source):
    return probe(s)


@router.post("/sources")
def register(s: Source):
    with tx() as c:
        c.execute("select id from source_catalog where id=%s", (s.report,))
        if c.fetchone():
            raise HTTPException(409, "Relatório já cadastrado.")
        c.execute("select * from control for update")
        if not c.fetchone()["enabled"]:
            raise HTTPException(409, "Retome a agenda para cadastrar uma fonte.")
    probe(s)
    with tx() as c:
        c.execute("select * from control for update")
        control = c.fetchone()
        if not control["enabled"]:
            raise HTTPException(409, "Retome as extrações antes de iniciar a carga.")
        c.execute("select id from runs where ended is null")
        if c.fetchone():
            raise HTTPException(409, "Aguarde o ciclo em andamento para cadastrar.")
        c.execute(
            """insert into source_catalog(id,name,provider,strategy,first_day)
            values(%s,%s,'gobi',%s,%s) on conflict do nothing returning id""",
            (s.report, s.name.strip(), s.kind, s.start),
        )
        if not c.fetchone():
            raise HTTPException(409, "Relatório já cadastrado.")
        run = create(
            c,
            "source",
            now().date() if s.kind in ("daily", "current") else s.start,
            now().date(),
            only=s.report,
        )
    explorer.CACHE.clear()
    return {"run": run}


def relation(db, r):
    if r in explorer.VIEWS:
        return db.table("cad." + explorer.VIEWS[r])
    if r in explorer.SCHEMA:
        return db.read_parquet(str(explorer.FILE.parent / str(r) / "*.parquet"))
    if path_for(r).exists():
        return db.read_parquet(str(path_for(r)))
    raise HTTPException(404, "Fonte ainda não publicada.")


@router.get("/keys/{report}")
def keys(report: int):
    with duckdb.connect(config=explorer.CONFIG) as db:
        db.execute("attach '/silver/nexus.duckdb' as cad (read_only)")
        return relation(db, report).columns


class Link(BaseModel):
    source: int
    target: int
    left: list[str] = Field(min_length=1, max_length=5)
    right: list[str] = Field(min_length=1, max_length=5)
    save: bool = False


@router.post("/links")
def link(p: Link):
    if p.source == p.target:
        raise HTTPException(422, "Escolha duas tabelas diferentes.")
    if len(p.left) != len(p.right) or any(
        len(set(v)) != len(v) for v in (p.left, p.right)
    ):
        raise HTTPException(422, "Escolha pares de campos sem repetições.")
    with duckdb.connect(config=explorer.CONFIG) as db:
        db.execute("attach '/silver/nexus.duckdb' as cad (read_only)")
        for alias, r, cols in (("src", p.source, p.left), ("dst", p.target, p.right)):
            table = relation(db, r)
            if not set(cols).issubset(table.columns):
                raise HTTPException(422, "Campo indisponível.")
            projection = ",".join(
                f"nullif(trim(cast({explorer.quote(k)} as varchar)),'') k{i}"
                for i, k in enumerate(cols)
            )
            table.project(projection).create_view(alias, replace=True)
        names = ",".join(f"k{i}" for i in range(len(p.left)))
        total, hits, repeated, extra, unique_hits = db.sql(f"""
            with grouped as (select {names},count(*) n from dst group by all)
            select count(*),count(n),countif(n>1),coalesce(sum(n-1),0),count(distinct row({names})) filter(where n>0)
            from src left join grouped using ({names})""").fetchone()
    if p.save:
        if not hits or repeated:
            raise HTTPException(
                409, "O destino precisa ser único e ter correspondências."
            )
        with tx() as c:
            c.execute(
                """insert into source_links(source_id,target_id,source_keys,target_keys,matched,total,repeated)
                values(%s,%s,%s,%s,%s,%s,%s) on conflict(source_id,target_id,source_keys,target_keys)
                do update set matched=excluded.matched,total=excluded.total,checked=now()""",
                (p.source, p.target, p.left, p.right, hits, total, repeated),
            )
        explorer.CACHE.clear()
    cardinality = (
        ("Muitos" if hits > unique_hits else "Um")
        + " para "
        + ("muitos" if repeated else "um")
    )
    return {
        "cardinality": cardinality if hits else "Sem correspondência",
        "total": total,
        "hits": hits,
        "repeated": repeated or 0,
        "extra": extra,
    }
