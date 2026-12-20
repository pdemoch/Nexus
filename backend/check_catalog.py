"""Reconcile sales and dimension selection using the current local files."""

import gzip
import json

import duckdb
from silver import NUMBERS
from silver_catalog import COLUMNS, FILE, sources


def check():
    src = sources()[152]
    with gzip.open("/bronze/" + src["path"]) as stream:
        rows = json.load(stream)
    last = {r["Codigo"].strip(): (i, r) for i, r in enumerate(rows, 1)}
    with duckdb.connect(
        str(FILE), read_only=True, config={"threads": 1, "memory_limit": "180MB"}
    ) as db:
        fields = COLUMNS[152].split("|")
        cols = ",".join(f'"{k}"' for k in fields)
        products = db.execute(f"select posicao_origem,{cols} from produtos").fetchall()
        if len(last) != len(products):
            raise ValueError("product_count")
        for i, *values in products:
            ordinal, row = last[values[0]]
            if ordinal != i:
                raise ValueError("product_order")
            for name, value in zip(fields, values, strict=True):
                if isinstance(row[name], str) and row[name].strip() != value:
                    raise ValueError("product_value")
        sums = ",".join(f"sum({key})" for key in NUMBERS)

        def totals(source):
            return db.execute(
                f"select referencia,count(*),{sums} from {source} group by 1 order by 1"
            ).fetchall()

        if totals("read_parquet('/silver/150/*.parquet')") != totals("vendas_150"):
            raise ValueError("daily_totals")
        counts = db.execute("""select count(*),count(*) filter(where bonificacao),
        count(*) filter(where canal_especial='Doações'),
        count(*) filter(where canal_especial='Próximo ao vencimento'),
        count(*) filter(where not (cliente_encontrado and produto_encontrado and hierarquia_encontrada))
        from vendas_150""").fetchone()
        print(
            dict(
                zip(
                    ("linhas", "bonificacoes", "eic", "fifeiro", "sem_cadastro"),
                    counts,
                    strict=True,
                )
            )
        )
        print("Produtos validados", len(last))


if __name__ == "__main__":
    check()
