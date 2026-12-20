"""Profile real Bronze files locally. Output contains aggregates only."""

import gzip
import json
import sys
import tempfile
from pathlib import Path

import duckdb
from db import tx

KEYS = {
    152: "Codigo",
    611: "a1_cod a1_loja",
    614: "a2_cod a2_loja",
    188: "cod loja",
    150: "id",
    591: "g1_filial g1_cod g1_comp g1_trt",
    624: "b8_filial b8_produto b8_local b8_lotectl b8_numlote",
    625: "b2_filial b2_cod b2_local",
    630: "zmt_filial zmt_ano zmt_mes zmt_region zmt_codven zmt_codprd",
    629: "filial pedido produto c6_local",
    590: "e2_filial e2_prefixo e2_num e2_parcela e2_tipo e2_fornece e2_loja",
    596: "e1_filial e1_prefixo e1_num e1_parcela e1_tipo e1_cliente e1_loja",
    592: "e5_filial e5_prefixo e5_numero e5_parcela e5_tipo e5_clifor e5_loja e5_data e5_seq e5_tipodoc",
    589: "f1_filial f1_doc f1_serie f1_fornece f1_loja d1_item",
    595: "f2_filial f2_doc f2_serie f2_cliente f2_loja d2_item",
    617: "d3_filial d3_emissao d3_doc d3_tm d3_cod d3_local d3_lotectl d3_op",
    619: "b9_filial b9_cod b9_local b9_data",
}
PRODUCTS = {
    150: "produto",
    589: "d1_cod",
    591: "g1_cod g1_comp",
    595: "d2_cod",
    617: "d3_cod",
    619: "b9_cod",
    624: "b8_produto",
    625: "b2_cod",
    629: "produto",
    630: "zmt_codprd",
}
LINKS = {
    150: [(611, "cliente loja"), (188, "cliente loja")],
    188: [(611, "cod loja")],
    589: [(614, "f1_fornece f1_loja")],
    590: [(614, "e2_fornece e2_loja")],
    595: [(611, "f2_cliente f2_loja")],
    596: [(611, "e1_cliente e1_loja")],
    592: [(611, "e5_clifor e5_loja"), (614, "e5_clifor e5_loja")],
}
OUT = Path("/out")


def source(report):
    with tx() as c:
        c.execute("SET TRANSACTION READ ONLY")
        c.execute(
            """select path,period,rows_count,sha256 from partitions where report=%s and rows_count>0
          order by period desc""",
            (report,),
        )
        return list(c)


def ident(k):
    return '"' + k.replace('"', '""') + '"'


def inspect(db, r):
    parts = source(r)
    if not parts:
        raise ValueError(f"Relatório {r} sem linhas para inferir campos")
    paths = ["/bronze/" + p["path"] for p in parts]
    with gzip.open(paths[0], "rt") as f:
        first = json.JSONDecoder().raw_decode(f.read(1048576).lstrip()[1:].lstrip())[0]
    cols = {k: "VARCHAR" for k in first}
    table = f"r{r}"
    db.execute(f"drop table if exists {table}")
    db.execute(
        f"""create table {table} as select * exclude(filename),
      split_part(filename,'/',4) as _period from read_json(?,columns={cols},format='array',filename=true,maximum_object_size=1048576)""",
        [paths],
    )
    n = db.execute(f"select count(*) from {table}").fetchone()[0]
    if n != sum(p["rows_count"] for p in parts):
        raise ValueError("count")
    empty = db.execute(
        "select "
        + ",".join(f"count(*)-count(nullif(trim({ident(k)}),''))" for k in cols)
        + f" from {table}"
    ).fetchone()
    fields = {
        k: {"blank": b, "sample_type": type(first[k]).__name__}
        for k, b in zip(cols, empty, strict=True)
    }
    stats = {"rows": n, "fields": fields, "keys": [], "links": []}
    keys = [KEYS[r]]
    if r == 150:
        keys += ["id status"]
    if r == 188:
        keys += ["id"]
    if r == 591:
        keys += ["g1_filial g1_cod g1_comp"]
    if r == 624:
        keys += ["b8_filial b8_chave", "b8_filial b8_produto b8_local b8_lotectl"]
    for key in keys:
        names = key.split()
        if r in (591, 624, 625):
            names.insert(0, "_period")
        expr = ",".join("trim(" + ident(k) + ")" for k in names)
        where = " and ".join(f"nullif(trim({ident(k)}),'') is not null" for k in names)
        groups = valid = 0
        # Buckets limit peak memory. Equality always uses the complete key.
        buckets = max(1, (n + 399999) // 400000)
        if buckets > 1:
            db.execute(
                f"create or replace table bins as select {','.join(ident(k) for k in names)}, hash({expr}) % {buckets} as bucket from {table} where {where} order by bucket"
            )
        for bucket in range(buckets):
            origin = (
                f"bins where bucket={bucket}"
                if buckets > 1
                else f"{table} where {where}"
            )
            g, v = db.execute(
                f"select count(*),coalesce(sum(c),0) from (select count(*) c from {origin} group by {expr})"
            ).fetchone()
            groups += g
            valid += v
        if buckets > 1:
            db.execute("drop table bins")
        stats["keys"].append(
            {"fields": " ".join(names), "missing": n - valid, "excess": valid - groups}
        )
    links = [(152, k) for k in PRODUCTS.get(r, "").split()] + LINKS.get(r, [])
    for target, source_key in links:
        src = source_key.split()
        dst = KEYS[target].split()
        on = " and ".join(f"trim(a.{ident(k)})=b.k{i}" for i, k in enumerate(src))
        valid = " and ".join(f"nullif(trim(a.{ident(k)}),'') is not null" for k in src)
        projection = ",".join(f"trim({ident(k)}) k{i}" for i, k in enumerate(dst))
        total, hits, ambiguous = (
            db.execute(f"""select count(*),count(b.matches),count(*) filter(where b.matches>1)
            from {table} a left join (select {projection},count(*) matches from r{target} group by all) b
            on {on} where {valid}""").fetchone()
        )
        stats["links"].append(
            {
                "target": target,
                "fields": source_key,
                "eligible": total,
                "hits": hits,
                "ambiguous": ambiguous,
            }
        )
    if r == 150:
        db.execute(
            "create temp table ids as select id from r150 group by id having count(*)>1"
        )
        stats["repeated_ids"] = db.execute("select count(*) from ids").fetchone()[0]
        db.execute(
            "create temp table pairs as select * from r150 semi join ids using(id)"
        )
        changes = db.execute(
            "select "
            + ",".join(
                f"count(*) filter(where trim(a.{ident(k)}) is distinct from trim(b.{ident(k)}))//2"
                for k in cols
            )
            + " from pairs a join pairs b using(id)"
        ).fetchone()
        stats["pair_differences"] = {
            k: v for k, v in zip(cols, changes, strict=True) if v
        }
    if r not in (152, 611, 614, 188):
        db.execute(f"drop table {table}")
    (OUT / f"{r}.json").write_text(
        json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf8"
    )
    print(r, n, stats["keys"], flush=True)


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as folder,
        duckdb.connect(
            folder + "/profile.db",
            config={
                "threads": 1,
                "memory_limit": "260MB",
                "preserve_insertion_order": False,
            },
        ) as db,
    ):
        requested = list(map(int, sys.argv[1:])) or list(KEYS)
        for report in dict.fromkeys([152, 611, 614, 188, *requested]):
            for attempt in range(3):
                try:
                    inspect(db, report)
                    break
                except (duckdb.IOException, FileNotFoundError):
                    if attempt == 2:
                        raise
