"""Supplementary tests for ambiguous business keys, without displaying records."""

import gzip
import json
from collections import Counter
from decimal import Decimal

from profile_nexus import KEYS, source


def records(part):
    with gzip.open("/bronze/" + part["path"]) as stream:
        return json.load(stream, parse_float=Decimal)


def assess(r, columns):
    seen = set()
    blanks = extras = total = 0
    for part in source(r):
        for row in records(part):
            values = tuple(
                str(row[k]).strip() if row[k] is not None else ""
                for k in columns.split()
            )
            if r in (591, 624, 625):
                values = (part["period"], *values)
            blanks += int("" in values)
            extras += int(values in seen)
            total += 1
            seen.add(values)
    print(r, columns, total, blanks, extras, flush=True)


def goals():
    results = Counter()
    for part in source(630):
        hist = Counter(tuple(sorted(r.items())) for r in records(part))
        rows = sum(hist.values())
        results["rows"] += rows
        results["excess"] += rows - len(hist)
        results["months"] += int(rows > len(hist))
        results["nonzero_excess"] += sum(
            n - 1
            for k, n in hist.items()
            if dict(k)["zmt_metacx"] or dict(k)["zmt_metars"]
        )
    print(630, dict(results), flush=True)


def products():
    groups = {}
    for part in source(152):
        for row in records(part):
            groups.setdefault(row["Codigo"].strip(), []).append(row)
    collisions = [rows for rows in groups.values() if len(rows) > 1]
    print(
        152,
        len(collisions),
        {
            k: sum(len({str(r[k]).strip() for r in rows}) > 1 for rows in collisions)
            for k in collisions[0][0]
        }
        if collisions
        else {},
        flush=True,
    )


if __name__ == "__main__":
    products()
    for report in (590, 596, 625):
        assess(report, KEYS[report])
    assess(591, "g1_filial g1_cod g1_comp")
    assess(624, "b8_filial b8_produto b8_local b8_lotectl")
    goals()
