from decimal import Decimal

from psycopg2.extras import Json


def ensure(ok, message):
    if not ok:
        raise ValueError(message)


def quantity(value):
    try:
        n = Decimal(str(value))
        ensure(n.is_finite() and 0 <= n <= 10**12, "Quantidade inválida.")
        return round(float(n), 6)
    except ArithmeticError:
        raise ValueError("Confira as quantidades.") from None


def overview(c, year):
    c.execute("SELECT stage,revision FROM cycles WHERE year=%s", (year,))
    state = c.fetchone() or {"stage": "portfolio", "revision": 0}
    start = f"{year - 1}-01"
    end = f"{year}-01"
    c.execute(
        "SELECT * FROM loads WHERE period='current' OR (period>=%s AND period<%s) ORDER BY period,source",
        (start, end),
    )
    loads = c.fetchall()
    covered = {r["period"] for r in loads if r["source"] == "150"}
    missing = [i for i in range(1, 13) if f"{year - 1}-{i:02}" not in covered]
    if state["stage"] == "portfolio":
        c.execute(
            """SELECT s.sku,coalesce(p.label,s.sku) label,p.segment,p.category,
        coalesce(jsonb_object_agg(right(period,2),qty) FILTER (WHERE source='150'),'{}') history,
        coalesce(sum(qty) FILTER (WHERE source='629'),0) site
        FROM sales s LEFT JOIN products p USING(sku)
        WHERE period>=%s AND period<%s GROUP BY s.sku,p.label,p.segment,p.category
        HAVING sum(qty)>0 ORDER BY s.sku""",
            (start, end),
        )
    else:
        c.execute("SELECT * FROM plans WHERE year=%s ORDER BY sku", (year,))
    return dict(**state, items=c.fetchall(), loads=loads, missing=missing)


def transition(c, year, command):
    c.execute(
        "INSERT INTO cycles(year,stage) VALUES(%s,'portfolio') ON CONFLICT DO NOTHING",
        (year,),
    )
    state = overview(c, year)
    stage = state["stage"]
    ensure(command.revision == state["revision"], "Ciclo alterado. Atualize a página.")
    ensure(stage != "approved", "Orçamento já aprovado.")
    items = {r["sku"]: r for r in state["items"]}
    if stage == "portfolio":
        ensure(
            not state["missing"],
            "Complete os doze meses do relatório 150 antes da aprovação.",
        )
        ensure(
            command.skus and set(command.skus) <= items.keys(),
            "Selecione produtos elegíveis.",
        )
        for sku in sorted(set(command.skus)):
            p = items[sku]
            c.execute(
                "INSERT INTO plans(year,sku,label,segment,category,history,site) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                (
                    year,
                    sku,
                    p["label"],
                    p["segment"],
                    p["category"],
                    Json(p["history"]),
                    p["site"],
                ),
            )
        next_stage = "forecast"
    elif stage == "forecast":
        for sku, p in items.items():
            values = [quantity(p["history"].get(f"{i:02}", 0)) for i in range(1, 13)]
            c.execute(
                "UPDATE plans SET forecast=%s,budget=%s WHERE year=%s AND sku=%s",
                (Json(values), Json(values), year, sku),
            )
        next_stage = "budget"
    else:
        ensure(
            command.values.keys() == items.keys(), "Confira os produtos do orçamento."
        )
        for sku, values in command.values.items():
            ensure(len(values) == 12, "São necessários doze meses.")
            c.execute(
                "UPDATE plans SET budget=%s WHERE year=%s AND sku=%s",
                (Json([quantity(n) for n in values]), year, sku),
            )
        next_stage = "approved" if command.approve else "budget"
    c.execute(
        "UPDATE cycles SET stage=%s,revision=revision+1,approved_at=CASE WHEN %s='approved' THEN now() END WHERE year=%s",
        (next_stage, next_stage, year),
    )
    c.execute(
        "INSERT INTO events(year,action,detail) VALUES (%s,%s,%s)",
        (year, next_stage, Json(command.model_dump())),
    )
