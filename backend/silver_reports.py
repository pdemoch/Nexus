"""Typed monthly materializations for all transactional and daily snapshot sources."""

import hashlib
import json
import time
from collections import defaultdict
from pathlib import Path

import duckdb
import source_silver
from db import tx
from dictionary_nexus import describe
from profile_nexus import LINKS, PRODUCTS
from silver_catalog import FILE, KEYS, TABLES

SCHEMA = {
    int(k): v
    for k, v in json.loads(
        Path(__file__).with_name("silver_fields.json").read_text()
    ).items()
}
BASE = Path("/silver")
VERSION = "typed-v1"


def inventory(report=None, month=None):
    with tx() as c:
        c.execute("SET TRANSACTION READ ONLY")
        c.execute(
            """select p.report,p.period,p.rows_count,p.path,p.sha256 from partitions p
            join tasks t on t.id=p.task where p.report=any(%s) and t.status!='skipped'
            and p.period like %s order by report,period""",
            ([report] if report else list(SCHEMA), (month or "") + "%"),
        )
        groups = defaultdict(list)
        for p in c:
            groups[p["report"], p["period"][:7]].append(p)
        return groups


def fingerprint(parts):
    if not parts or any(not p["sha256"] for p in parts):
        raise ValueError("incomplete")
    data = [(p["period"], p["sha256"], p["rows_count"]) for p in parts]
    report = parts[0]["report"]
    # Invalidate only reports whose extraction layout has changed.
    stamp = [VERSION, SCHEMA[report], data] if report in (592, 630) else [VERSION, data]
    return hashlib.sha256(json.dumps(stamp).encode()).hexdigest()


def projection(r):
    expr = []
    for k in SCHEMA[r]:
        kind = describe(k)[1]
        if kind == "DATE":
            expr.append(f"try_strptime(nullif(trim({k}),''),'%Y%m%d')::date as {k}")
            expr.append(
                f"case when try_strptime(trim({k}),'%Y%m%d') is null then nullif(trim({k}),'') end as {k}_invalida"
            )
        elif kind == "DECIMAL":
            expr.append(f"""case when {k} is null then null when regexp_full_match(trim({k}),'-?[0-9]+([.][0-9]{{1,10}})?')
                       then cast({k} as decimal(32,10))
                       when regexp_full_match(lower(trim({k})),'-?[0-9]+([.][0-9]+)?e-?[0-9]+')
                       and cast(cast({k} as decimal(32,10)) as double)=cast({k} as double)
                       then cast({k} as decimal(32,10)) else error('numeric {k}') end as {k}""")
        else:
            expr.append(f"trim({k}) as {k}")
    ref = "split_part(filename,'/',4)"
    if r == 630:
        ref += "||'-01'"
    expr.append(f"({ref})::date as referencia")
    return ",".join(expr)


def build(db, r, month, parts, token):
    directory = BASE / str(r)
    directory.mkdir(exist_ok=True)
    file = directory / f"{month}.parquet"
    tmp = file.with_suffix(".partial")
    cols = {k: "VARCHAR" for k in SCHEMA[r]}
    files = ["/bronze/" + p["path"] for p in parts]
    try:
        db.execute(
            f"""copy (select {projection(r)} from read_json(?,format='array',columns={cols},
            filename=true,maximum_object_size=1048576)) to '{tmp}' (format parquet, compression zstd,
            row_group_size 8192,kv_metadata {{bronze_sha256:'{token}'}})""",
            [files],
        )
        totals = dict(
            db.execute(
                "select referencia::varchar,count(*) from read_parquet(?) group by 1",
                [str(tmp)],
            ).fetchall()
        )
        expected = {
            p["period"] + ("-01" if r == 630 else ""): p["rows_count"]
            for p in parts
            if p["rows_count"]
        }
        if totals != expected:
            raise ValueError("count")
        if fingerprint(inventory(r, month)[r, month]) != token:
            raise ValueError("source_changed")
        tmp.replace(file)
    finally:
        tmp.unlink(missing_ok=True)


def save(result):
    tmp = BASE / "reports.tmp"
    tmp.write_text(json.dumps(result))
    tmp.replace(BASE / "reports.json")


def sync_reports(db):
    groups = inventory()
    state = BASE / "reports.json"
    result = json.loads(state.read_text()) if state.exists() else {}
    for r in sorted(
        SCHEMA, key=lambda n: sum(len(v) for (k, _), v in groups.items() if k == n)
    ):
        months = [m for k, m in groups if k == r]
        if not months:
            continue
        meta = BASE / str(r)
        hashes = {}
        if meta.exists() and any(meta.glob("*.parquet")):
            hashes = {
                Path(path).stem: token.decode()
                for path, token in db.execute(
                    "select file_name,value from parquet_kv_metadata(?) where key='bronze_sha256'",
                    [str(meta / "*.parquet")],
                ).fetchall()
            }
        errors = {}
        changed = 0
        for month in reversed(months):
            try:
                parts = groups[r, month]
                token = fingerprint(parts)
                if hashes.get(month) == token:
                    continue
                try:
                    build(db, r, month, parts, token)
                except (ValueError, OSError, duckdb.IOException):
                    # A worker may replace the Bronze file after the initial scan.
                    latest = inventory(r, month)[r, month]
                    fresh = fingerprint(latest)
                    if fresh == token:
                        raise
                    build(db, r, month, latest, fresh)
                changed += 1
            except (ValueError, OSError, duckdb.Error) as e:
                errors[month] = type(e).__name__
                print("Falha", r, month, type(e).__name__, flush=True)
        result[str(r)] = {
            "months": len(months),
            "updated": changed,
            "errors": errors,
            "timestamp": time.time(),
        }
        save(result)
        print("Silver", r, len(months), changed, len(errors), flush=True)
    return result


def coverage(state):
    if not FILE.exists():
        return
    with duckdb.connect(
        str(FILE), read_only=True, config={"threads": 1, "memory_limit": "180MB"}
    ) as db:
        for key, entry in state.items():
            r = int(key)
            if not entry or entry["errors"]:
                continue
            path = str(BASE / str(r) / "*.parquet")
            links = [(152, k) for k in PRODUCTS.get(r, "").split()] + LINKS.get(r, [])
            entry["links"] = []
            for target, cols in links:
                right = KEYS[target].split(",")
                on = " and ".join(
                    f"nullif(s.{a},'')=d.{b}"
                    for a, b in zip(cols.split(), right, strict=True)
                )
                rows, hits = db.execute(
                    f"""select count(*),count(d.{right[0]}) from read_parquet(?) s
                    left join {TABLES[target]} d on {on}""",
                    [path],
                ).fetchone()
                entry["links"].append(
                    {
                        "from": r,
                        "to": target,
                        "left": cols.replace(" ", " + "),
                        "right": " + ".join(right),
                        "matched": hits,
                        "total": rows,
                        "candidate": r == 592,
                    }
                )
            checks = [k + "_invalida" for k in SCHEMA[r] if describe(k)[1] == "DATE"]
            expr = "+".join(f"count({k})" for k in checks) or "0"
            entry["invalidDates"] = db.execute(
                f"select {expr} from read_parquet(?)", [path]
            ).fetchone()[0]
        from relationships import enrich

        enrich(db, state)
    save(state)


if __name__ == "__main__":
    from silver import connect

    while True:
        with connect() as db:
            state = sync_reports(db)
        coverage(state)
        source_silver.sync()
        time.sleep(300)
