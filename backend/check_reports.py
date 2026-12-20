"""Independent daily row counts and exact numeric reconciliation for Silver."""

import gzip
import json
from decimal import Decimal

from dictionary_nexus import describe
from silver import connect
from silver_reports import BASE, SCHEMA, inventory


def verify(db, r, groups):
    fields = [k for k in SCHEMA[r] if describe(k)[1] == "DECIMAL"]
    sums = ",".join(f"coalesce(sum({k}),0)" for k in fields)
    parquet = BASE / str(r)
    results = db.execute(
        f"select referencia::varchar,count(*),{sums} from read_parquet(?) group by 1",
        [str(parquet / "*.parquet")],
    ).fetchall()
    actual = {day: values for day, *values in results}
    count = 0
    errors = []
    for (report, _), parts in groups.items():
        if r != report:
            continue
        for p in parts:
            with gzip.open("/bronze/" + p["path"]) as stream:
                rows = json.load(stream, parse_float=Decimal)
            ref = p["period"] + ("-01" if r == 630 else "")
            raw = [len(rows), *(sum(row[k] or 0 for row in rows) for k in fields)]
            count += len(rows)
            if raw != actual.pop(ref, [0] * len(raw)) or len(rows) != p["rows_count"]:
                errors.append(ref)
    print(r, count, len(errors), len(actual), flush=True)
    return not errors and not actual


if __name__ == "__main__":
    import sys

    groups = inventory()
    requested = list(map(int, sys.argv[1:])) or [
        591,
        624,
        625,
        589,
        590,
        592,
        630,
        595,
        596,
        617,
        629,
        619,
    ]
    with connect() as db:
        results = [verify(db, r, groups) for r in requested]
    if not all(results):
        raise SystemExit(1)
