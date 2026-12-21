from datetime import date
from typing import Literal

import duckdb
from fastapi import APIRouter, HTTPException
from finance_audit import INTERNAL_CODE
from finance_gold import DEST
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/engineering")


def analytical_view(db):
    # Preserva a Gold integral para auditoria.
    db.read_parquet(str(DEST)).create_view("ledger")
    db.execute(f"""create view movimentos as select * from ledger
        where (case when rota='PMP' then fornecedor_se5 else codigo_se5 end)
        is distinct from '{INTERNAL_CODE}'""")
    db.execute("""create view gold as select * from movimentos
        where rota is distinct from 'PMR' or (
            nullif(trim(nf),'') is not null and emissao is not null
            and dia is not null and valor > 0
        )""")


class Finance(BaseModel):
    route: Literal["PMR", "PMP"]
    month: str | None = Field(None, pattern=r"^[0-9]{4}-(0[1-9]|1[012])$")
    code: str | None = Field(None, max_length=128)
    store: str | None = Field(None, max_length=128)
    key: str | None = Field(None, max_length=1024)
    search: str = Field("", max_length=100)
    page: int = Field(0, ge=0, le=1000000)


def rows(db, sql, args):
    result = db.execute(sql, args)
    names = [x[0] for x in result.description]
    return [dict(zip(names, row, strict=True)) for row in result.fetchall()]


@router.post("/finance")
def finance(p: Finance):
    if not DEST.exists():
        raise HTTPException(503, "Gold indisponível")
    with duckdb.connect(config={"threads": 1, "memory_limit": "230MB"}) as db:
        analytical_view(db)
        if p.key:
            return {
                "history": rows(
                    db,
                    """select dia,tipo,motivo,valor,situacao,sequencia,documento,parcela,
            emissao,titulo,vencimento,dias,filial,serie,especie from gold where chave=? and rota=? order by dia,sequencia,rid""",
                    [p.key, p.route],
                )
            }
        month = (
            p.month
            or db.execute(
                "select strftime(max(dia),'%Y-%m') from gold where rota=?", [p.route]
            ).fetchone()[0]
        )
        if not month or month.startswith("0000"):
            raise HTTPException(422)
        start = date.fromisoformat(month + "-01")
        db.execute(
            """create temp table recorte as select * from gold
           where rota=? and dia>=? and dia<? + interval '1 month'
           and (? is null or (codigo=? and loja=?))
           and contains(lower(concat_ws(' ',nome,codigo,loja,documento)),lower(?))""",
            [p.route, start, start, p.code, p.code, p.store, p.search],
        )
        stats = """count(*) movimentos,sum(valor) total,
            sum(valor*dias)/nullif(sum(valor),0) prazo"""
        summary = rows(
            db, f"select {stats} from recorte where situacao='Incluído'", []
        )[0]
        reasons = rows(
            db, "select situacao,count(*) n from recorte group by 1 order by 2 desc", []
        )
        if p.code is None:
            sql = """select codigo,loja,nome,countif(situacao='Incluído') movimentos,
              sum(valor) filter(where situacao='Incluído') total,
              sum(valor*dias) filter(where situacao='Incluído') /
              nullif(sum(valor) filter(where situacao='Incluído'),0) prazo
              from recorte group by codigo,loja,nome order by total desc nulls last,codigo,loja"""
        else:
            sql = """select dia,emissao,documento,parcela,valor,tipo,situacao,dias,chave
              from recorte order by dia desc,rid"""
        detail = rows(db, sql + " limit 26 offset ?", [25 * p.page])
        return {
            "month": month,
            "summary": summary,
            "reasons": reasons,
            "items": detail[:25],
            "more": len(detail) > 25,
            "updated": DEST.stat().st_mtime,
        }
