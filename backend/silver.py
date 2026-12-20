"""Incremental, read-only Bronze consumer for Gobi report 150."""

import hashlib
import json
import os
import time
from collections import defaultdict
from pathlib import Path

import duckdb
from db import tx
from silver_catalog import refresh

ROOT = Path("/silver/150")
VERSION = "150-v1"
TEXT = [
    "filial",
    "filialestfatu",
    "id",
    "origem",
    "operacao",
    "cfop",
    "pedido",
    "pedido_cliente",
    "vendedor",
    "modalidade",
    "canal",
    "regional",
    "cliente",
    "razaosocial",
    "loja",
    "uf",
    "municipio",
    "local",
    "produto",
    "descricao",
    "cod_motivo_corte",
    "desc_motivo_corte",
    "status",
]
NUMBERS = [
    "qtpedido",
    "qtfatura",
    "qtcd",
    "qtpendencia",
    "qtcorte",
    "qtestoque",
    "vlpedido",
    "vlcorte",
    "vlfatura",
    "vlcd",
    "vlpendencia",
]
DATES = ["dtapedido", "dtaentrega"]


def inventory(month=None):
    with tx() as c:
        c.execute("SET TRANSACTION READ ONLY")
        c.execute(
            """select period,path,rows_count,sha256 from partitions
            where report=150 and period like %s order by period""",
            ((month or "") + "%",),
        )
        return list(c)


def fingerprint(parts):
    if not parts or any(not p["sha256"] for p in parts):
        raise ValueError("hash")
    source = [(p["period"], p["sha256"], p["rows_count"]) for p in parts]
    return hashlib.sha256(json.dumps([VERSION, source]).encode()).hexdigest()


def query():
    cols = {name: "VARCHAR" for name in TEXT + NUMBERS + DATES}
    fields = [f'trim("{k}") as "{k}"' for k in TEXT]
    fields.extend(
        f"""case when regexp_full_match({k},'-?[0-9]+([.][0-9]{{1,4}})?')
         then cast({k} as decimal(22,4)) else error('numeric {k}') end as {k}"""
        for k in NUMBERS
    )
    fields.extend(
        [
            "strptime(dtapedido,'%Y%m%d')::date as dtapedido",
            "strptime(nullif(trim(dtaentrega),'') ,'%Y%m%d')::date as dtaentrega",
            "split_part(filename,'/',4)::date as referencia",
        ]
    )
    return f"""select {",".join(fields)} from read_json(?,format='array',columns={cols},filename=true,maximum_object_size=1048576)"""


def publish(db, month, parts):
    stamp = fingerprint(parts)
    file = ROOT / f"{month}.parquet"
    if file.exists():
        old = db.execute(
            "select value from parquet_kv_metadata(?) where key='bronze_sha256'",
            [str(file)],
        ).fetchone()
        if old and old[0].decode() == stamp:
            return False
    tmp = file.with_suffix(".partial")
    try:
        paths = ["/bronze/" + p["path"] for p in parts]
        db.execute(
            f"""copy ({query()}) to '{tmp}' (format parquet,compression zstd,
            row_group_size 8192,kv_metadata {{bronze_sha256:'{stamp}'}})""",
            [paths],
        )
        actual = db.execute(
            """select referencia::varchar,count(*),count(*) filter(where dtapedido is distinct from referencia)
            from read_parquet(?) group by 1""",
            [str(tmp)],
        ).fetchall()
        expected = {p["period"]: p["rows_count"] for p in parts if p["rows_count"]}
        if (
            any(errors for _, _, errors in actual)
            or {d: n for d, n, _ in actual} != expected
        ):
            raise ValueError("reconciliation")
        if fingerprint(inventory(month)) != stamp:
            raise ValueError("source_changed")
        tmp.replace(file)
        return True
    finally:
        tmp.unlink(missing_ok=True)


def sync(db):
    groups = defaultdict(list)
    for row in inventory():
        groups[row["period"][:7]].append(row)
    changed = 0
    failures = {}
    for month in reversed(groups):
        try:
            try:
                changed += publish(db, month, groups[month])
            except (duckdb.IOException, FileNotFoundError, ValueError):
                fresh = inventory(month)
                if not fresh or len(fresh) < len(groups[month]):
                    raise
                changed += publish(db, month, fresh)
        except (duckdb.Error, ValueError, OSError) as exc:
            failures[month] = type(exc).__name__
            print("Falha", month, type(exc).__name__, flush=True)
    dimensions = False
    if groups:
        try:
            dimensions = refresh()
        except (duckdb.Error, ValueError, OSError) as exc:
            failures["catalog"] = type(exc).__name__
            print("Falha no catálogo", type(exc).__name__, flush=True)
    result = {
        "catalog_updated": dimensions,
        "timestamp": time.time(),
        "months": len(groups),
        "updated": changed,
        "errors": failures,
    }
    tmp = ROOT / "status.tmp"
    tmp.write_text(json.dumps(result))
    tmp.replace(ROOT / "status.json")
    print(
        "Meses", len(groups), "atualizados", changed, "erros", len(failures), flush=True
    )
    return result


def connect():
    return duckdb.connect(
        config={
            "memory_limit": "180MB",
            "threads": 1,
            "temp_directory": "/silver/tmp",
            "preserve_insertion_order": False,
        }
    )


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True, parents=True)
    with connect() as db:
        while True:
            sync(db)
            if os.getenv("ONCE"):
                break
            time.sleep(300)
