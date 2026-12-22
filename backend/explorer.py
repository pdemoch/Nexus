"""Read-only local explorer. Reports and columns are selected from the catalog."""

import gzip
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Literal

import duckdb
import ijson
from catalog import REPORTS
from db import sources, tx
from dictionary_nexus import GRAIN, describe
from fastapi import APIRouter, Header, HTTPException, Request, Response
from finance_gold import DEST as GOLD
from pydantic import BaseModel, Field
from silver_catalog import FILE, TABLES
from silver_reports import SCHEMA
from source_silver import path_for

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
        catalog = sources(c)
        c.execute("select * from source_links order by id")
        custom_links = c.fetchall()
        c.execute("select id,kind,started,ended from runs order by id desc limit 1")
        run = c.fetchone()
        c.execute("select max(last_day) as last_day from runs where ended is not null")
        completed = c.fetchone()["last_day"]
    reports = [
        {
            "id": r,
            "name": name,
            "kind": kind,
            "connected": r not in REPORTS,
            "grain": GRAIN.get(r, "Fonte Gobi · dados por referência"),
            **counts.get(r, {}),
        }
        for r, name, kind in [(s["id"], s["name"], s["strategy"]) for s in catalog]
    ]
    result = {
        "reports": reports,
        "run": run,
        "completedThrough": completed,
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
        d.execute("select * from source_links") if False else None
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
    with duckdb.connect(config=CONFIG) as d:
        for item in catalog:
            r = item["id"]
            if not item["builtin"] and path_for(r).exists():
                result["silver"][r] = {
                    "view": f"fonte_{r}",
                    "rows": d.read_parquet(str(path_for(r))).count("*").fetchone()[0],
                }
    for link in custom_links:
        if all(link[k] in result["silver"] for k in ("source_id", "target_id")):
            result["links"].append(
                {
                    "from": link["source_id"],
                    "to": link["target_id"],
                    "left": " + ".join(link["source_keys"]),
                    "right": " + ".join(link["target_keys"]),
                    "route": "Manual · " + link["checked"].strftime("%d/%m/%Y"),
                    "matched": link["matched"],
                    "total": link["total"],
                }
            )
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


GoldReport = Literal["movimentos", "pmr", "pmp"]
GOLD_FILTERS = {
    "movimentos": "true",
    "pmr": "rota='PMR' and situacao='Incluído'",
    "pmp": "rota='PMP' and situacao='Incluído'",
}


@router.get("/periods/{report}")
def periods(report: int | GoldReport):
    if report in GOLD_FILTERS:
        if not GOLD.exists():
            return []
        with duckdb.connect(config=CONFIG) as db:
            latest = db.execute(
                f"select max(dia) from read_parquet(?) where {GOLD_FILTERS[report]}",
                [str(GOLD)],
            ).fetchone()[0]
        return [{"period": latest}] if latest else []
    with tx() as c:
        if report not in REPORTS:
            c.execute("select 1 from source_catalog where id=%s", (report,))
            if not c.fetchone():
                raise HTTPException(404)
        c.execute(
            """select p.period,p.rows_count,p.captured from partitions p join tasks t on t.id=p.task
            where p.report=%s and t.status!='skipped' order by p.period desc""",
            (report,),
        )
        return c.fetchall()


class Page(BaseModel):
    report: int | GoldReport
    layer: Literal["bronze", "silver", "gold"]
    period: str = Field(max_length=12)
    end: date | None = None
    page: int = Field(0, ge=0, le=100000)
    sort: int = Field(-1, ge=-1, le=200)
    desc: bool = False
    query: str = Field("", max_length=100)
    column: int = Field(-1, ge=-1, le=200)


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def check_range(start, end):
    if start > end:
        raise HTTPException(422, "Intervalo invertido")


@router.get("/volumes")
def volumes(start: date, end: date):
    check_range(start, end)
    with tx() as c:
        c.execute(
            """
            select p.report, sum(p.rows_count) as rows, sum(p.bytes) as bytes,
                   max(p.captured) as latest
            from partitions p join tasks t on t.id=p.task
            where t.status!='skipped' and p.period <> 'current'
            and (case when length(p.period)=7 then p.period||'-01' else p.period end)
            between %s and %s group by p.report
        """,
            (start.isoformat(), end.isoformat()),
        )
        return c.fetchall()


def partitions(p):
    with tx() as c:
        if p.end:
            try:
                start = date.fromisoformat(p.period)
            except ValueError as exc:
                raise HTTPException(422) from exc
            check_range(start, p.end)
            if REPORTS.get(p.report, (None, None))[1] == "current":
                raise HTTPException(422)
            c.execute(
                """
                select p.period,p.path,p.rows_count from partitions p join tasks t on t.id=p.task where p.report=%s and t.status!='skipped'
                and (case when length(p.period)=7 then p.period||'-01' else p.period end)
                between %s and %s order by p.period
            """,
                (p.report, start.isoformat(), p.end.isoformat()),
            )
        else:
            c.execute(
                "select period,path,rows_count from partitions where report=%s and period=%s",
                (p.report, p.period),
            )
        return c.fetchall()


def display_value(value):
    if value is None:
        return None
    if isinstance(value, Decimal):
        if value.is_zero():
            return "0"
        whole, _, fraction = format(value, "f").partition(".")
        fraction = fraction.rstrip("0")
        return whole + "." + fraction if fraction else whole
    return str(value)


def read_page(p, output=None):
    r = p.report
    if p.layer == "gold":
        if r not in GOLD_FILTERS or not GOLD.exists():
            raise HTTPException(404)
        try:
            start = date.fromisoformat(p.period)
        except ValueError as exc:
            raise HTTPException(422) from exc
        end = p.end or start
        check_range(start, end)
        source = f"""select dia,rota,situacao,valor,banco,nome,documento,nf,titulo,dias,
                     * exclude(dia,rota,situacao,valor,banco,nome,documento,nf,titulo,dias)
                     from read_parquet(?) where dia between ? and ? and {GOLD_FILTERS[r]}"""
        with duckdb.connect(config=CONFIG) as db:
            return query_page(db, p, source, [str(GOLD), start, end], output)
    if r not in REPORTS:
        with tx() as c:
            c.execute("select 1 from source_catalog where id=%s", (r,))
            if not c.fetchone():
                raise HTTPException(404)
    parts = partitions(p)
    empty = {"fields": [], "rows": [], "total": 0}
    if not parts:
        if p.end:
            return empty
        raise HTTPException(404)
    args = []
    if p.layer == "bronze":
        files = {"/bronze/" + x["path"]: x["period"] for x in parts if x["rows_count"]}
        if not files:
            return empty
        with gzip.open(next(iter(files))) as f:
            first = next(ijson.items(f, "item"))
        cols = {k: "VARCHAR" for k in first}
        db = duckdb.connect(config=CONFIG)
    else:
        refs = [x["period"] + ("-01" if r == 630 else "") for x in parts]
        if r not in REPORTS:
            if not path_for(r).exists():
                raise HTTPException(404)
            db = duckdb.connect(config=CONFIG)
            source = (
                "select * from read_parquet(?) where referencia in (select unnest(?))"
            )
            args = [str(path_for(r)), [x["period"] for x in parts]]
        elif r in SCHEMA:
            paths = sorted(
                {str(FILE.parent / str(r) / (ref[:7] + ".parquet")) for ref in refs}
            )
            if not all(Path(path).exists() for path in paths):
                raise HTTPException(404)
            db = duckdb.connect(config=CONFIG)
            source = "select *,row_number() over () as posicao_origem from read_parquet(?) where referencia in (select unnest(?::date[]))"
            args = [paths, refs]
        elif r not in VIEWS or not FILE.exists():
            raise HTTPException(404)
        else:
            db = duckdb.connect(str(FILE), read_only=True, config=CONFIG)
            source = "select * from " + VIEWS[r]
        if r == 150:
            source += " where referencia in (select unnest(?::date[]))"
            args = [refs]
    with db:
        if p.layer == "bronze":
            if p.end:
                source = """select * exclude(filename), row_number() over () as ordinality
                    from read_json(?, format='array', columns=?,filename=true)
                    join (select unnest(?) as filename, unnest(?) as referencia_bronze)
                    using(filename)"""
                args = [list(files), cols, list(files), list(files.values())]
            else:
                db.read_json(
                    next(iter(files)),
                    format="array",
                    columns=cols,
                    maximum_object_size=1048576,
                ).create_view("raw_source")
                source = "select *,row_number() over () as ordinality from raw_source"
        return query_page(db, p, source, args, output)


def query_page(db, p, source, args, output):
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
        args += [
            p.query.replace(",", ".")
            if str(meta[names.index(k)][1]).startswith("DECIMAL")
            else p.query
            for k in search
        ]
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
    if p.layer == "gold":
        default, tie = "dia", ",rid"
    elif p.layer == "bronze":
        default, tie = "ordinality", ",ordinality"
    elif p.report == 150:
        default, tie = "id", ",id,status"
    else:
        default, tie = "posicao_origem", ",posicao_origem"
    order = names[p.sort] if p.sort >= 0 else default
    query = (
        "select * " + sql + " order by " + order + (" desc" if p.desc else " asc") + tie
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
        "rows": [[display_value(v) for v in row] for row in rows],
    }


@router.post("/page")
def page(p: Page):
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

    temp = TemporaryDirectory()
    try:
        output = Path(temp.name) / "dados.xlsx"
        with LOCK:
            read_page(p, output)
        if not output.exists():
            raise HTTPException(404)
        return FileResponse(
            output,
            filename=f"Nexus-{p.report}-{p.layer}-{p.period}{'-a-' + str(p.end) if p.end else ''}.xlsx",
            headers={"Cache-Control": "no-store"},
            background=BackgroundTask(temp.cleanup),
        )
    except Exception:
        temp.cleanup()
        raise
