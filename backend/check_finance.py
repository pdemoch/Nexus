"""Reconcile published monthly indicators against the actual movements."""

import math

import duckdb
from finance_api import Finance, finance
from finance_gold import DEST


def check():
    with duckdb.connect() as db:
        db.read_parquet(str(DEST)).create_view("g")
        invalid = db.sql("""
            select count(*) from g where situacao='Incluído' and (
                motivo='CMP' or tipo not in ('VL','BL') or emissao is null or dias is null or dias<0
                or (rota='PMR' and dias is distinct from dia-titulo)
                or chave in (select chave from g where tipo in ('E2','ES','V2') and chave is not null))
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
    if "comparison" in result or {"mode", "types"} & Query.model_fields.keys():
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


if __name__ == "__main__":
    check()
    check_pmr()
