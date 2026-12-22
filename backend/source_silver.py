"""Publicação conservadora das novas fontes. Preserva zeros e chaves como texto."""

import time
from pathlib import Path

import duckdb
from db import tx

ROOT = Path("/silver/connected")


def path_for(report):
    return ROOT / f"{int(report)}.parquet"


def publish(report, parts):
    target = path_for(report)
    columns = {
        field: "VARCHAR"
        for p in parts
        for field in p["fields"] or []
        if field not in {"referencia", "posicao_origem"}
    }
    if not columns and target.exists():
        with duckdb.connect() as db:
            columns = {k: "VARCHAR" for k in db.read_parquet(str(target)).columns[2:]}
    if any(k.lower() in {"referencia", "posicao_origem", "filename"} for k in columns):
        raise ValueError("Coluna reservada")
    tmp = target.with_suffix(".partial")
    tmp.unlink(missing_ok=True)
    with duckdb.connect(config={"threads": 1, "memory_limit": "256MB"}) as db:
        if columns:
            files = ["/bronze/" + p["path"] for p in parts]
            db.execute(
                """create table stage as
                select referencia,row_number() over() as posicao_origem,* exclude(filename,referencia)
                from read_json(?,format='array',columns=?,filename=true)
                join (select unnest(?) filename,unnest(?) referencia) using(filename)""",
                [files, columns, files, [p["period"] for p in parts]],
            )
        else:
            db.execute("create table stage(referencia varchar,posicao_origem bigint)")
        if db.sql("select count(*) from stage").fetchone()[0] != sum(
            p["rows_count"] for p in parts
        ):
            raise ValueError("Contagem divergente")
        db.table("stage").write_parquet(str(tmp), compression="zstd")
    tmp.replace(target)


def sync():
    with tx() as c:
        c.execute("""select id from source_catalog s where not builtin and provider='gobi'
          and not exists(select 1 from tasks t join runs r on r.id=t.run
          where t.report=s.id and (r.ended is null or (r.kind='source' and t.status='failed'
              and not exists(select 1 from tasks recovery where recovery.report=t.report
                and recovery.period=t.period and recovery.status='done'))))""")
        ids = [s["id"] for s in c]
    for report in ids:
        with tx() as c:
            c.execute(
                "select * from partitions where report=%s order by period", (report,)
            )
            parts = c.fetchall()
        target = path_for(report)
        if parts and (
            not target.exists()
            or max(x["captured"].timestamp() for x in parts) > target.stat().st_mtime
        ):
            try:
                publish(report, parts)
            except (duckdb.Error, OSError, ValueError) as exc:
                print("Publicação pendente", report, type(exc).__name__)


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True)
    while True:
        sync()
        time.sleep(30)
