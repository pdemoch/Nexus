"""Reconcile published monthly indicators against the actual movements."""

import math

import duckdb
from finance_api import Finance, finance
from finance_audit import INTERNAL_CODE, OPERATIONAL_TYPES
from finance_gold import DEST


def check():
    with duckdb.connect() as db:
        db.read_parquet(str(DEST)).create_view("g")
        invalid = db.sql(f"""
            select count(*) from g where situacao='Incluído' and (
                codigo='{INTERNAL_CODE}' or motivo='CMP' or tipo not in ('VL','BL') or emissao is null or dias is null or dias<0
                or nullif(trim(banco),'') is null or recpag is distinct from if(rota='PMR','R','P')
                or (rota='PMP' and (nf is null or exists (
                    select 1 from unnest(string_split(coalesce(g.produtos,''),'|')) t(tp)
                    where t.tp not in {OPERATIONAL_TYPES}
                )))
                or (rota='PMR' and (dias is distinct from dia-titulo or nota_normal is not true
                    or itens_comerciais is not true or produtos is null or produtos not in ('PA','ME','ME|PA')))
                or revisar or estornado_por is not null
                or chave in (select chave from g where tipo in ('E2','ES','V2')
                    and chave is not null and estorna is null))
        """).fetchone()[0]
        if invalid:
            raise ValueError("Movimento indevido")
        for route in ("PMR", "PMP"):
            result = finance(Finance(route=route))
            movements = db.execute(
                """select valor,dia,case when rota='PMR' then titulo else emissao end from g
                where rota=? and strftime(dia,'%Y-%m')=? and situacao='Incluído'""",
                [route, result["month"]],
            ).fetchall()
            total = sum(v for v, _, _ in movements)
            weighted = sum(v * (d - i).days for v, d, i in movements)
            s = result["summary"]
            if len(movements) != s["movimentos"] or (
                total
                and (
                    s["total"] != total
                    or not math.isclose(s["prazo"], float(weighted / total))
                )
            ):
                raise ValueError("Divergência de prazo")
            key = db.execute(
                """select chave from g where rota=? group by chave
                having countif(tipo='CP')>0 and countif(situacao='Incluído')>0 limit 1""",
                [route],
            ).fetchone()
            if key:
                h = finance(Finance(route=route, key=key[0]))["history"]
                if not any(
                    r["tipo"] == "CP" and r["situacao"] != "Incluído" for r in h
                ):
                    raise ValueError("Compensação ausente no detalhe")
            print(route, result["month"], len(movements), "OK")


def check_pmr():
    from pmr import Breakdown, Dossier, Query, Title, connection, dossier, pmr, title

    with connection() as db:
        invalid, lost, pmp_delta = db.sql("""
            select countif(rota='PMR' and (nullif(trim(nf),'') is null or emissao is null
                or dia is null or valor is null or valor<=0)),
                (select count(*) from movimentos where rota='PMR' and situacao='Incluído')
                - countif(rota='PMR' and situacao='Incluído'),
                (select count(*) from movimentos where rota='PMP') - countif(rota='PMP')
            from gold""").fetchone()
        if invalid or lost or pmp_delta:
            raise ValueError("Divergência na base fiscal do PMR ou alteração do PMP")
        period = db.sql("""select strftime(max(dia),'%Y-%m') from gold
              where rota='PMR' and situacao='Incluído'""").fetchone()[0]
        sample = db.execute(
            """select dia,titulo,vencimento,contratado,valor,chave
           from gold where rota='PMR' and situacao='Incluído'
           and strftime(dia,'%Y-%m')=?""",
            [period],
        ).fetchall()
    result = pmr(Query(start=period, end=period))
    if result["summary"]["registros"] != len(sample) or any(
        not row["movimentos"] or not row["total"] for row in result["items"]
    ):
        raise ValueError("PMR de caixa com linhas sem recebimento")
    if "comparison" not in result or {"comparison", "mode", "types"} & Query.model_fields.keys():
        raise ValueError("O PMR não deve oferecer cenários alternativos")
    for group in ("months", "regions"):
        if sum(r["total"] for r in result[group]) != result["summary"]["total"]:
            raise ValueError(group)
    for idx, key in [(0, "realizado"), (2, "venc"), (3, "previsto")]:
        total = sum(row[4] for row in sample if row[idx])
        numerator = sum((row[idx] - row[1]).days * row[4] for row in sample if row[idx])
        if total and not math.isclose(float(numerator / total), result["summary"][key]):
            raise ValueError(key)
    if not title(Title(key=sample[0][-1]))["products"]:
        raise ValueError("NF sem itens")
    top = result["items"][0]
    request = Dossier(start=period, end=period, client=top["cliente"])
    audit = dossier(request)
    groups = audit["groups"]
    if (
        audit["summary"]["total"] != top["total"]
        or sum(g["recebido"] or 0 for g in groups) != top["total"]
        or sum(g["quantidade"] for g in groups if g["included"]) != top["movimentos"]
        or sum(g["quantidade"] for g in groups) != audit["summary"]["registros"]
        or any(g["recebido"] is not None for g in groups if not g["included"])
    ):
        raise ValueError("Dossiê divergente do ranking")
    request.group = Breakdown(**groups[0])
    if len(dossier(request)["items"]) != min(groups[0]["quantidade"], 25):
        raise ValueError("Detalhamento do grupo incompleto")
    print("PMR ponderado, totais, dossiê e itens OK")


def check_pmp():
    import asyncio
    from decimal import Decimal
    from xml.etree import ElementTree
    from zipfile import ZipFile

    from pmr import (
        Breakdown,
        Dossier,
        Query,
        Title,
        connection,
        payment_dossier,
        payment_pmr,
        payment_title,
    )

    with connection(True) as db:
        period = db.sql("""select strftime(max(dia),'%Y-%m') from gold
            where situacao='Incluído'""").fetchone()[0]
        count, total, term = db.execute(
            """select count(*),sum(valor),
            sum(valor*(dia-emissao))/sum(valor) from gold
            where situacao='Incluído' and strftime(dia,'%Y-%m')=?""",
            [period],
        ).fetchone()
    query = Query(start=period, end=period)
    r = payment_pmr(query)
    if (
        r["summary"]["movimentos"] != count
        or r["summary"]["total"] != total
        or not math.isclose(r["summary"]["realizado"], term)
        or any(sum(x["total"] for x in r[k]) != total for k in ("regions", "months"))
    ):
        raise ValueError("PMP divergente dos movimentos operacionais")
    top = r["items"][0]
    req = Dossier(start=period, end=period, client=top["cliente"])
    audit = payment_dossier(req)
    if sum(g["recebido"] or 0 for g in audit["groups"]) != top["total"]:
        raise ValueError("Dossiê do fornecedor divergente")
    req.group = Breakdown(**next(g for g in audit["groups"] if g["included"]))
    item = payment_dossier(req)["items"][0]
    invoice = payment_title(Title(key=item["chave"], query=query))
    if not invoice["products"] or any(
        not x["operacional"] or x["produto"] not in OPERATIONAL_TYPES
        for x in invoice["products"]
    ):
        raise ValueError("Itens da nota operacional inválidos")
    export = payment_pmr(query.model_copy(update={"excel": True}))
    try:
        with ZipFile(export.path) as xlsx:
            sheet = ElementTree.fromstring(xlsx.read("xl/worksheets/sheet1.xml"))
        lines = sheet.findall(".//{*}row")
        col = next(c.get("r")[:-1] for c in lines[0] if c.findtext(".//{*}t") == "peso")
        paid = sum(
            Decimal(c.findtext("{*}v"))
            for row in lines[1:]
            for c in row
            if c.get("r").rstrip("0123456789") == col
        )
        if len(lines) != count + 1 or paid != total:
            raise ValueError("Exportação PMP divergente")
    finally:
        asyncio.run(export.background())
    print("PMP ponderado, dossiê, itens e Excel OK")


def check_charges():
    from collections import defaultdict

    from pmr import connection, reconcile_title, rows

    with connection(True) as db:
        history = rows(
            db,
            """select chave,dia,sequencia,tipo,motivo,valor,valor_titulo,revisar,situacao,banco,recpag
            from gold where chave in (
              select chave from gold group by chave
              having bool_or(situacao='Incluído') and bool_or(tipo in ('JR','MT'))
            )""",
            [],
        )
    groups = defaultdict(list)
    for row in history:
        if row["tipo"] in ("JR", "MT") and row["situacao"] == "Incluído":
            raise ValueError("Encargo com peso adicional no PMP")
        groups[row["chave"]].append(row)
    matched = 0
    for group in groups.values():
        c = reconcile_title(group)
        if c["conciliado"]:
            matched += 1
            if (
                abs(
                    c["baixas"]
                    + c["descontos"]
                    + c["compensacoes"]
                    - c["juros"]
                    - c["multa"]
                    - group[0]["valor_titulo"]
                )
                >= 0.005
            ):
                raise ValueError("Conciliação de encargos divergente")
    print("PMP com encargos", matched, "conciliados de", len(groups), "títulos")


def check_bank_totals():
    from datetime import timedelta

    from catalog import now
    from pmr import Query, payment_pmr, pmr

    end = now().date().replace(day=1)
    start = end.replace(year=end.year-int(end.month<=6),month=(end.month+5)%12+1)
    from publication import outcomes

    published = outcomes()["metrics"]
    for report in (pmr, payment_pmr):
        query = Query(start=start.strftime("%Y-%m"), end=(end-timedelta(days=1)).strftime("%Y-%m"))
        result = report(query)
        key = "PMR" if report is pmr else "PMP"
        metrics = published.get(key, {})
        if (metrics.get("movimentos", 0) != result["summary"]["movimentos"]
            or metrics.get("total") != result["summary"]["total"]
            or (metrics and not math.isclose(metrics["prazo"], result["summary"]["realizado"]))):
            raise ValueError("Visão geral divergente")
        for filtered in (False, True):
            if filtered:
                if not result["region_options"]:
                    break
                query.filters = {"regional": result["region_options"][:1]}
                result = report(query)
            if report is pmr and result["summary"]["movimentos"]:
                comparison = {r["category"]: r for r in result["comparison"]}
                total = comparison.pop("total")
                for field in ("previous", "current_value"):
                    if sum(r[field] for r in comparison.values()) != total[field]:
                        raise ValueError("Composição do comparativo divergente")
                if (total["current_value"] != result["summary"]["total"]
                    or not math.isclose(total["current_days"], result["summary"]["realizado"])):
                    raise ValueError("Comparativo diverge do PMR oficial")
                if sum(r["total"] for r in result["regions"]) != total["current_value"]:
                    raise ValueError("Total regional divergente")
            groups = result["banks"]["banks"]
            if result["banks"]["scoped"] != filtered or any(
                not r["code"] or sum(item["excluded"] for item in r["reasons"]) != r["excluded"] or r["included"] + r["excluded"] != r["gross"] for r in groups
            ) or sum(r["included"] for r in groups) != (result["summary"]["total"] or 0):
                raise ValueError("Baixas por banco divergentes")
    print("Baixas por banco conciliadas com e sem filtros")


if __name__ == "__main__":
    check_bank_totals()
    check()
    check_pmr()
    check_pmp()
    check_charges()
