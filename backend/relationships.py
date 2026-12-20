from collections import defaultdict


def hierarchy(db):
    rows = db.execute("""
        select referencia,g1_filial,g1_cod,g1_comp from read_parquet('/silver/591/*.parquet')
        qualify referencia=max(referencia) over ()
    """).fetchall()
    children = defaultdict(set)
    for _, branch, parent, child in rows:
        if parent and child:
            children[branch, parent].add((branch, child))
    # Iterative traversal keeps shared components and avoids a fixed depth limit.
    depths = {}
    cycles = set()
    for root in children:
        stack = [(root, iter(children[root]))]
        active = {root}
        while stack:
            node, edges = stack[-1]
            child = next(edges, None)
            if child is None:
                depths[node] = max(
                    (1 + depths.get(c, 0) for c in children[node]), default=0
                )
                active.remove(node)
                stack.pop()
            elif child in active:
                cycles.add((node, child))
            elif child in children and child not in depths:
                active.add(child)
                stack.append((child, iter(children[child])))
    return {
        "day": str(rows[0][0]) if rows else None,
        "parents": len(children),
        "intermediate": len(set(children) & set().union(*children.values())),
        "depth": None if cycles else max(depths.values(), default=0),
        "cycles": len(cycles),
    }


MOV = "e5_filial e5_numero e5_prefixo e5_parcela e5_tipo"
RECEIVE = "e1_filial e1_num e1_prefixo e1_parcela e1_tipo e1_cliente e1_loja"
PAY = "e2_filial e2_num e2_prefixo e2_parcela e2_tipo e2_fornece e2_loja"
PATHS = [
    (592, 596, MOV + " e5_cliente e5_loja", RECEIVE, "PMR"),
    (592, 590, MOV + " e5_clifor e5_loja", PAY, "PMP"),
    (
        596,
        595,
        "e1_filial e1_num e1_prefixo e1_cliente e1_loja",
        "f2_filial f2_doc f2_serie f2_cliente f2_loja",
        "PMR",
    ),
    (
        590,
        589,
        "e2_filial e2_num e2_prefixo e2_fornece e2_loja",
        "f1_filial f1_doc f1_serie f1_fornece f1_loja",
        "PMP",
    ),
]


def measure(db, source, target, left, right, route):
    def keys(fields):
        parts = []
        for i, name in enumerate(fields.split()):
            field = f"nullif(trim({name}), '')"
            if name.endswith("_parcela"):
                field = f"coalesce(trim({name}), '')"
            if i == 1:  # Document number only. Never change the original columns.
                clean = f"case when regexp_full_match({field}, '[0-9]+[.]0+') then split_part({field}, '.', 1) else upper({field}) end"
                field = f"case when {field} is not null then coalesce(nullif(ltrim({clean}, '0'), ''), '0') end"
            parts.append(f"{field} as k{i}")
        return ",".join(parts)

    cols = ",".join(f"k{i}" for i in range(len(left.split())))
    total, matched, multiple = db.execute(f"""
        with dest as (
            select {keys(right)},count(*) as copies
            from read_parquet('/silver/{target}/*.parquet') group by all
        )
        select count(*),count(copies),count(*) filter(where copies>1)
        from (select {keys(left)} from read_parquet('/silver/{source}/*.parquet'))
        left join dest using ({cols})
    """).fetchone()
    return {
        "from": source,
        "to": target,
        "left": left.replace(" ", " + "),
        "right": right.replace(" ", " + "),
        "matched": matched,
        "total": total,
        "multiple": multiple,
        "route": route,
        "candidate": True,
    }


def enrich(db, state):
    for spec in PATHS:
        if all(state.get(str(i)) and not state[str(i)]["errors"] for i in spec[:2]):
            state[str(spec[0])]["links"].append(measure(db, *spec))
    if state.get("591") and not state["591"]["errors"]:
        state["591"]["hierarchy"] = hierarchy(db)
