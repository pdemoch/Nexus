"""Read-only local explorer. Reports and columns are selected from the catalog."""

import gzip
import json
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Literal

import duckdb
import ijson
from catalog import REPORTS
from db import tx
from dictionary_nexus import GRAIN, describe
from fastapi import APIRouter, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from silver_catalog import FILE, TABLES
from silver_reports import SCHEMA

router = APIRouter(prefix="/api/engineering")
VIEWS = {**TABLES, 188: "hierarquia_comercial", 150: "vendas_150"}
LOCK = Lock()
CACHE = {}
CONFIG = {"memory_limit": "180MB", "threads": 1, "preserve_insertion_order": True}


def local(request: Request, response: Response, x_nexus: str = Header()):
    if (
        request.url.hostname not in ("127.0.0.1", "localhost", "::1")
        or x_nexus != "desktop"
    ):
        raise HTTPException(403)
    response.headers["Cache-Control"] = "no-store"


def overview():
    with tx() as c:
        c.execute("""select report,count(*) parts,sum(rows_count) n,sum(bytes) size,max(captured) latest
            from partitions group by report""")
        counts = {p["report"]: p for p in c}
        c.execute("select id,kind,started,ended from runs order by id desc limit 1")
        run = c.fetchone()
    reports = [
        {"id": r, "name": name, "kind": kind, "grain": GRAIN[r], **counts.get(r, {})}
        for r, (name, kind) in REPORTS.items()
    ]
    result = {
        "reports": reports,
        "run": run,
        "silver": {},
        "links": [],
        "quality": {},
        "sync": None,
    }
    status = Path("/silver/150/status.json")
    if status.exists():
        result["sync"] = json.loads(status.read_text())
    if not FILE.exists():
        return result
    with duckdb.connect(str(FILE), read_only=True, config=CONFIG) as d:
        for r, view in VIEWS.items():
            result["silver"][r] = {
                "view": view,
                "rows": d.execute(f"select count(*) from {view}").fetchone()[0],
            }
        path = FILE.parent / "reports.json"
        extra = json.loads(path.read_text()) if path.exists() else {}
        result["materializations"] = extra
        for r in SCHEMA:
            record = extra.get(str(r))
            if record and not record["errors"]:
                pattern = str(FILE.parent / str(r) / "*.parquet")
                rows = d.execute(
                    "select count(*) from read_parquet(?)", [pattern]
                ).fetchone()[0]
                result["silver"][r] = {"view": f"relatorio_{r}", "rows": rows}
        vals = d.execute("""select count(*) filter(where cliente_encontrado),
            count(*) filter(where hierarquia_encontrada),count(*) filter(where produto_encontrado),
            count(*) filter(where coordenador_assumido_pelo_gerente),
            count(*) filter(where coordenador_nome is null),count(*) filter(where executivo_nome is null),
            count(*) filter(where bonificacao) from vendas_150""").fetchone()
        total = result["silver"][150]["rows"]
        for i, (dest, source, target) in enumerate(
            [
                (611, "cliente + loja", "a1_cod + a1_loja"),
                (188, "cliente + loja", "cod + loja"),
                (152, "produto", "Codigo"),
            ]
        ):
            result["links"].append(
                {
                    "from": 150,
                    "to": dest,
                    "left": source,
                    "right": target,
                    "matched": vals[i],
                    "total": total,
                }
            )
        matched = d.execute(
            "select count(*) from hierarquia h join clientes c on h.cod=c.a1_cod and h.loja=c.a1_loja"
        ).fetchone()[0]
        result["links"].append(
            {
                "from": 188,
                "to": 611,
                "left": "cod + loja",
                "right": "a1_cod + a1_loja",
                "matched": matched,
                "total": result["silver"][188]["rows"],
            }
        )
        for entry in extra.values():
            if not entry["errors"]:
                result["links"].extend(entry.get("links", []))
        repeated = d.execute(
            "select count(*) from (select id from read_parquet('/silver/150/*.parquet') group by id having count(*)>1)"
        ).fetchone()[0]
        result["quality"] = {
            "manager": vals[3],
            "noCoordinator": vals[4],
            "noExecutive": vals[5],
            "bonus": vals[6],
            "repeated": repeated,
        }
    result["silverBytes"] = FILE.stat().st_size + sum(
        p.stat().st_size for p in FILE.parent.glob("*/*.parquet")
    )
    return result


@router.get("/overview")
def summary():
    with LOCK:
        if CACHE.get("until", 0) < monotonic():
            CACHE["result"] = overview()
            CACHE["until"] = monotonic() + 30
        return CACHE["result"]


@router.get("/periods/{report}")
def periods(report: int):
    if report not in REPORTS:
        raise HTTPException(404)
    with tx() as c:
        c.execute(
            """select p.period,p.rows_count,p.captured from partitions p join tasks t on t.id=p.task
            where p.report=%s and t.status!='skipped' order by p.period desc""",
            (report,),
        )
        return c.fetchall()


class Page(BaseModel):
    report: int
    layer: Literal["bronze", "silver"]
    period: str = Field(max_length=12)
    page: int = Field(0, ge=0, le=100000)
    sort: int = Field(-1, ge=-1, le=200)
    desc: bool = False
    query: str = Field("", max_length=100)
    column: int = Field(-1, ge=-1, le=200)


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def read_page(p, output=None):
    r = p.report
    with tx() as c:
        c.execute(
            "select path,rows_count from partitions where report=%s and period=%s",
            (r, p.period),
        )
        part = c.fetchone()
    if not part:
        raise HTTPException(404)
    args = []
    if p.layer == "bronze":
        if not part["rows_count"]:
            return {"fields": [], "rows": [], "total": 0}
        path = "/bronze/" + part["path"]
        with gzip.open(path) as f:
            first = next(ijson.items(f, "item"))
        cols = {k: "VARCHAR" for k in first}
        db = duckdb.connect(config=CONFIG)
    else:
        if r in SCHEMA:
            path = FILE.parent / str(r) / (p.period[:7] + ".parquet")
            if not path.exists():
                raise HTTPException(404)
            db = duckdb.connect(config=CONFIG)
            source = "select *,row_number() over () as posicao_origem from read_parquet(?) where referencia=?::date"
            args = [str(path), p.period + "-01" if r == 630 else p.period]
        elif r not in VIEWS or not FILE.exists():
            raise HTTPException(404)
        else:
            db = duckdb.connect(str(FILE), read_only=True, config=CONFIG)
            source = "select * from " + VIEWS[r]
        if r == 150:
            source += " where referencia=?::date"
            args = [p.period]
    with db:
        if p.layer == "bronze":
            db.read_json(
                path, format="array", columns=cols, maximum_object_size=1048576
            ).create_view("raw_source")
            source = "select *,row_number() over () as ordinality from raw_source"
            args = []
        meta = db.execute(f"select * from ({source}) a limit 0", args).description
        names = [quote(m[0]) for m in meta]
        if max(p.sort, p.column) >= len(names):
            raise HTTPException(422)
        search = names if p.column < 0 else [names[p.column]]
        sql = f"from ({source}) a"
        if p.query:
            sql += " where " + " or ".join(
                f"contains(lower(cast({k} as varchar)),lower(?))" for k in search
            )
            args += [p.query] * len(search)
        counts = db.execute(
            "select count(*),"
            + ",".join(
                f"count(*)-count(nullif(trim(cast({k} as varchar)),''))" for k in names
            )
            + " "
            + sql,
            args,
        ).fetchone()
        fields = [
            {
                "name": m[0],
                "type": str(m[1]),
                "blank": counts[i + 1],
                "label": describe(m[0])[0],
            }
            for i, m in enumerate(meta)
        ]
        order = (
            names[p.sort]
            if p.sort >= 0
            else (
                "ordinality"
                if p.layer == "bronze"
                else "posicao_origem"
                if r != 150
                else "id"
            )
        )
        tie = (
            ",ordinality"
            if p.layer == "bronze"
            else ",posicao_origem"
            if r != 150
            else ",id,status"
        )
        query = (
            "select * "
            + sql
            + " order by "
            + order
            + (" desc" if p.desc else " asc")
            + tie
        )
        if output is not None:
            from spreadsheet import write_book

            if not counts[0]:
                raise HTTPException(404)
            write_book(output, db.execute(query, args), fields, p.layer)
            return None
        query += " limit 25 offset ?"
        rows = db.execute(query, [*args, p.page * 25]).fetchall()
        return {
            "total": counts[0],
            "fields": fields,
            "rows": [[str(v) if v is not None else None for v in row] for row in rows],
        }


@router.post("/page")
def page(p: Page):
    if p.report not in REPORTS:
        raise HTTPException(404)
    with LOCK:
        try:
            return read_page(p)
        except (duckdb.Error, OSError, StopIteration) as exc:
            raise HTTPException(503, "Dados em atualização") from exc


@router.post("/excel")
def excel(p: Page):
    from tempfile import TemporaryDirectory

    from fastapi.responses import FileResponse
    from starlette.background import BackgroundTask

    if p.report not in REPORTS:
        raise HTTPException(404)
    temp = TemporaryDirectory()
    try:
        output = Path(temp.name) / "dados.xlsx"
        with LOCK:
            read_page(p, output)
        if not output.exists():
            raise HTTPException(404)
        return FileResponse(
            output, filename=f"Nexus-{p.report}-{p.layer}-{p.period}.xlsx",
            headers={"Cache-Control": "no-store"},
            background=BackgroundTask(temp.cleanup),
        )
    except Exception:
        temp.cleanup()
        raise
