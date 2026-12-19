import calendar
import os
import urllib.request
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from io import BytesIO
from zoneinfo import ZoneInfo

import ijson
from openpyxl import load_workbook
from planning import ensure, quantity
from psycopg2.extras import execute_values


def product(value):
    code = str(value or "").strip()
    ensure(0 < len(code) <= 100, "Código de produto inválido.")
    return code


def workbook(content, year):
    book = load_workbook(BytesIO(content), read_only=True, data_only=True)
    try:
        rows = book["Vendas"].iter_rows(values_only=True)
        ensure(
            tuple(next(rows))
            == ("SKU", "Produto", "Segmento", "Categoria", *range(1, 13), "Site"),
            "Use os cabeçalhos do modelo Excel.",
        )
        products = {}
        sales = []
        for row in rows:
            if all(x is None for x in row):
                continue
            sku = product(row[0])
            ensure(
                sku not in products and row[1],
                "Cada SKU precisa de nome e uma única linha.",
            )
            products[sku] = (sku, *[str(v or "") for v in row[1:4]])
            for i, n in enumerate(row[4:16], 1):
                sales.append(("150", f"{year - 1}-{i:02}", sku, quantity(n)))
            sales.append(("629", f"{year - 1}-anual", sku, quantity(row[16])))
        ensure(products, "Planilha vazia.")
        return sales, list(products.values())
    finally:
        book.close()


def gobi(report, year, month):
    ensure(report in (150, 152, 629), "Fonte não disponível.")
    today = datetime.now(ZoneInfo("America/Sao_Paulo"))
    ensure(
        report == 152 or (year - 1, month) < (today.year, today.month),
        "Use um mês já encerrado.",
    )
    token = os.getenv("GOBI_TOKEN", "")
    base = os.getenv("GOBI_API_URL", "").rstrip("/")
    ensure(token and base.startswith("https://"), "Confira a configuração Gobi.")
    totals = defaultdict(Decimal)
    products = {}
    for day in (
        [0] if report == 152 else range(1, calendar.monthrange(year - 1, month)[1] + 1)
    ):
        url = f"{base}/v1/reports/{report}/data?streaming=true&format=json"
        if day:
            date = f"{year - 1}-{month:02}-{day:02}"
            url += f"&start_date={date}&end_date={date}"
        with urllib.request.urlopen(
            urllib.request.Request(url, headers={"Authorization": token}), timeout=400
        ) as stream:
            first = stream.read(1)
            while first and first.isspace():
                first = stream.read(1)
            ensure(first == b"[", "Formato Gobi inesperado.")

            class Reader:
                prefix = first

                def read(self, n=-1):
                    if not n:
                        return b""
                    chunk = self.prefix
                    self.prefix = b""
                    return chunk + stream.read(n - len(chunk) if n > 0 else -1)

            for row in ijson.items(Reader(), "item"):
                if report == 152:
                    sku = product(row.get("Codigo"))
                    products.setdefault(
                        sku,
                        (
                            sku,
                            row.get("Descricao") or sku,
                            row.get("Cod. Grupo"),
                            row.get("Categoria"),
                        ),
                    )
                else:
                    dt = str(row["dtapedido" if report == 150 else "data_emissao"])
                    ensure(
                        dt == date.replace("-", ""),
                        "Data divergente.",
                    )
                    totals[product(row["produto"])] += Decimal(
                        str(quantity(row["qtpedido" if report == 150 else "qtd"]))
                    )
    ensure(products or totals, "Carga vazia. Dados anteriores preservados.")
    return [
        (str(report), f"{year - 1}-{month:02}", s, q) for s, q in totals.items()
    ], list(products.values())


def publish(c, year, sales, products, origin):
    c.execute(
        "INSERT INTO cycles(year,stage) VALUES(%s,'portfolio') ON CONFLICT DO NOTHING",
        (year,),
    )
    c.execute(
        "UPDATE cycles SET revision=revision+1 WHERE year=%s AND stage='portfolio'",
        (year,),
    )
    ensure(c.rowcount, "O portfólio já foi aprovado.")
    if products:
        execute_values(
            c,
            "INSERT INTO products VALUES %s ON CONFLICT(sku) DO UPDATE SET label=excluded.label,segment=excluded.segment,category=excluded.category",
            products,
        )
    counts = defaultdict(int)
    if products:
        counts["152", "current"] = len(products)
    for source, period, _, _ in sales:
        counts[source, period] += 1
    if origin == "Excel":
        c.execute("DELETE FROM sales WHERE left(period,4)=%s", (str(year - 1),))
        c.execute("DELETE FROM loads WHERE left(period,4)=%s", (str(year - 1),))
    elif any(source == "629" for source, _ in counts):
        c.execute(
            "DELETE FROM sales WHERE source='629' AND period=%s", (f"{year - 1}-anual",)
        )
        c.execute(
            "DELETE FROM loads WHERE source='629' AND period=%s", (f"{year - 1}-anual",)
        )
    for (source, period), count in counts.items():
        c.execute("DELETE FROM sales WHERE source=%s AND period=%s", (source, period))
        c.execute(
            "INSERT INTO loads VALUES(%s,%s,%s,now()) ON CONFLICT(source,period) DO UPDATE SET rows_count=excluded.rows_count,loaded_at=now()",
            (source, period, count),
        )
    if sales:
        execute_values(c, "INSERT INTO sales VALUES %s", sales)
    c.execute("INSERT INTO events(year,action) VALUES (%s,%s)", (year, origin))
