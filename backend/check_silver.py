"""Independent full reconciliation, without printing customer data."""

import gzip
import json
from decimal import Decimal

from silver import NUMBERS, ROOT, connect, inventory


def raw_totals(part):
    with gzip.open("/bronze/" + part["path"]) as f:
        rows = json.load(f, parse_float=Decimal)
    return (len(rows), *(sum(r[k] for r in rows) for k in NUMBERS))


def check():
    sums = ",".join(f"sum({k})" for k in NUMBERS)
    with connect() as db:
        stats = db.execute(f"""select referencia::varchar,count(*),{sums}
                 from read_parquet('/silver/150/*.parquet') group by 1""").fetchall()
    silver = {d: tuple(values) for d, *values in stats}
    missing = []
    pending = []
    parts = inventory()
    for p in parts:
        day = p["period"]
        try:
            raw = raw_totals(p)
        except FileNotFoundError:
            latest = next((r for r in inventory(day[:7]) if r["period"] == day), None)
            if not latest:
                pending.append(day)
                silver.pop(day, None)
                continue
            p = latest
            raw = raw_totals(p)
        if raw[0] != p["rows_count"] or raw != silver.pop(
            day, (0,) * (1 + len(NUMBERS))
        ):
            missing.append(day)
    print(
        json.dumps(
            {
                "meses": len(list(ROOT.glob("*.parquet"))),
                "dias": len(parts),
                "linhas": sum(r[1] for r in stats),
                "divergencias": missing,
                "indisponiveis": pending,
                "dias_extras": sorted(silver),
            }
        )
    )
    if missing or pending or silver or not parts:
        raise SystemExit(1)


if __name__ == "__main__":
    check()
