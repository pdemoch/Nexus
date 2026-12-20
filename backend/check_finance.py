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
                motivo='CMP' or tipo not in ('VL','BL') or emissao is null or dias<0
                or chave in (select chave from g where tipo in ('E2','ES','V2') and chave is not null))
        """).fetchone()[0]
        if invalid:
            raise ValueError("Movimento indevido")
        for route in ("PMR", "PMP"):
            result = finance(Finance(route=route))
            movements = db.execute(
                """select valor,dia,emissao from g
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


if __name__ == "__main__":
    check()
