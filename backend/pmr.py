"""Painel PMR. As agregações são feitas sobre as baixas, nunca sobre itens."""

from calendar import monthrange
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

import duckdb
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from finance_api import analytical_view, rows
from finance_gold import DEST
from pydantic import BaseModel, Field
from spreadsheet import write_book
from starlette.background import BackgroundTask

router = APIRouter(prefix="/api/engineering")

FACETS = (
    "filial",
    "especie",
    "tipo",
    "regional",
    "segmento",
    "status_cliente",
    "motivo",
    "gerente_nome",
    "coordenador_nome",
    "executivo_nome",
    "canal",
)
MONTH = r"^[1-9][0-9]{3}-(0[1-9]|1[012])$"


class Query(BaseModel):
    mode: Literal["cash", "custom", "original"] = "cash"
    start: str = Field(pattern=MONTH)
    end: str = Field(pattern=MONTH)
    filters: dict[str, list[str]] = Field(default_factory=dict, max_length=16)
    types: list[str] = Field(
        default_factory=lambda: ["VL", "BL"], min_length=1, max_length=40
    )
    search: str = Field("", max_length=100)
    client: str | None = Field(None, max_length=512)
    sort: str = ""
    desc: bool = True
    page: int = Field(0, ge=0, le=100000)
    excel: bool = False


def connection():
    if not DEST.exists():
        raise HTTPException(503)
    db = duckdb.connect(config={"threads": 1, "memory_limit": "280MB"})
    analytical_view(db)
    return db


class Lookup(BaseModel):
    start: str = Field("1000-01", pattern=MONTH)
    end: str = Field("9999-12", pattern=MONTH)
    term: str = Field(min_length=3, max_length=100)


@router.post("/pmr/clients")
def clients(p: Lookup):
    with connection() as db:
        return rows(
            db,
            """
           select distinct nome,cnpj from gold where rota='PMR' and nome is not null and situacao='Incluído'
           and strftime(dia,'%Y-%m') between ? and ?
           and contains(lower(concat_ws(' ',nome,cnpj,codigo)),lower(?))
           order by nome,cnpj limit 15""",
            [p.start, p.end, p.term],
        )


@router.get("/pmr/options")
def options():
    with connection() as db:
        return {
            k: [
                r[0]
                for r in db.sql(
                    f"select distinct coalesce(nullif({k},''),'Sem cadastro') v from gold where rota='PMR' order by 1"
                ).fetchall()
            ]
            for k in FACETS
        } | {
            "produtos": [
                r[0]
                for r in db.sql(
                    """select distinct unnest(string_split(coalesce(produtos,'Sem cadastro'),'|')) from gold where rota='PMR' order by 1"""
                ).fetchall()
            ]
        }


def rate(col):
    return f"sum(peso*({col}))/nullif(sum(peso) filter(where ({col}) is not null),0)"


STATS = f"""count(peso) movimentos,sum(peso) total,{rate("dias")} realizado,
{rate("vencimento-inicio_prazo")} venc,{rate("contratado-inicio_prazo")} previsto"""
DETAIL = """select cliente,cnpj,codigo,loja,regional,segmento,status_cliente,gerente_nome,coordenador_nome,executivo_nome,
filial,serie,coalesce(nf,documento) nota,parcela,emissao,titulo,valor_titulo,valor_nf,contratado,vencimento,dia,valor,peso,
case when peso is not null then dias end realizado,vencimento-inicio_prazo venc,contratado-inicio_prazo previsto,
dia-vencimento atraso,produtos,especie,tipo,motivo,situacao,sequencia"""


def export(db):
    temp = TemporaryDirectory()
    try:
        path = Path(temp.name) / "PMR.xlsx"
        cur = db.execute(DETAIL + " from base order by dia,rid")
        write_book(
            path,
            cur,
            [{"name": m[0], "type": str(m[1])} for m in cur.description],
            "silver",
        )
        return FileResponse(
            path,
            filename="PMR.xlsx",
            headers={"Cache-Control": "no-store"},
            background=BackgroundTask(temp.cleanup),
        )
    except Exception:
        temp.cleanup()
        raise


def prepare_base(db, p: Query, key=None):
    start = date.fromisoformat(p.start + "-01")
    end = date.fromisoformat(p.end + "-01")
    end = end.replace(day=monthrange(end.year, end.month)[1])
    if end < start:
        raise HTTPException(422)
    args = [start, end, p.search]
    where = """rota='PMR' and dia between ? and ? and contains(lower(concat_ws(' ',nome,cnpj,codigo,documento,nf)),lower(?))"""
    for k, v in p.filters.items():
        if k == "produtos" and len(v) <= 100:
            if v:
                where += " and list_has_any(string_split(coalesce(produtos,'Sem cadastro'),'|'),?::varchar[])"
                args.append(v)
            continue
        if k not in FACETS or len(v) > 5000:
            raise HTTPException(422)
        if v:
            where += (
                f" and coalesce(nullif({k},''),'Sem cadastro') in (select unnest(?))"
            )
            args.append(v)
    name = "coalesce(nullif(nome,''),'Código '||codigo||' / '||loja)"
    if p.client:
        where += f" and {name}=?"
        args.append(p.client)
    if key is not None:
        where += " and chave=?"
        args.append(key)
    db.execute(
        f"""create temp table base as with period_rows as (
        select *, bool_or(tipo in ('ES','E2')) over (
          partition by filial,serie,documento,coalesce(parcela,''),especie,codigo,loja,sequencia
        ) and tipo <> 'VL' reversed_line
        from gold where rota='PMR' and dia between ? and ?
    ), selected as (
        select *, list_contains(?::varchar[],tipo) chosen from period_rows where {where}
    ), decisions as (
        select * exclude(situacao,dias),{name} cliente,
        case when tipo in ('ES','E2') then 'Fora · estorno'
             when revisar then 'Fora · título com estorno ou carteira descontada'
             when titulo is null then 'Fora · sem emissão do título'
             when dia<titulo then 'Fora · anterior à emissão'
             when tipo in ('VL','BL') and motivo='CMP' then 'Fora · baixa por compensação'
             else 'Incluído' end common_rule,
        case when tipo in ('VL','BL') then common_rule else 'Fora · sem entrada de caixa' end cash_rule,
        case when chosen then common_rule else 'Fora · tipo desmarcado' end custom_rule,
        case when reversed_line then 'Fora · sequência estornada' else 'Incluído' end original_rule,
        case when ?='original' then emissao else titulo end inicio_prazo,
        case when ?='original' then greatest(dia-emissao,0) else dia-titulo end dias,
        dia-titulo raw_days
        from selected)
        select *,case ? when 'original' then original_rule when 'cash' then cash_rule
             else custom_rule end situacao,
             case when situacao='Incluído' then valor end peso from decisions""",
        [start, end, p.types, *args, p.mode, p.mode, p.mode],
    )
    return start, end


@router.post("/pmr")
def pmr(p: Query):
    with connection() as db:
        start, end = prepare_base(db, p)
        if p.mode == "cash":
            # O histórico do título continua consultando a Gold completa.
            db.execute("delete from base where peso is null")
        if p.excel:
            return export(db)
        summary = rows(
            db,
            f"""select {STATS},count(distinct (filial,serie,nf,codigo,loja))
        filter(where peso is not null) notas, count(*) registros from base""",
            [],
        )[0]
        summary["days"] = (end - start).days + 1
        groups = {}
        for k, expr in [
            ("months", "strftime(dia,'%Y-%m')"),
            ("regions", "coalesce(nullif(regional,''),'Sem cadastro')"),
        ]:
            groups[k] = rows(
                db,
                f"select {expr} grupo,{STATS} from base where peso is not null group by 1 order by 1",
                [],
            )
        reasons = rows(
            db, "select situacao,count(*) n from base group by 1 order by 2 desc", []
        )
        if p.client:
            sql = DETAIL + ",chave,rid from base"
            fallback = "dia"
            tie = "rid"
        else:
            sql = f"""select cliente,string_agg(distinct codigo,', ' order by codigo) codigos,
            string_agg(distinct segmento,', ' order by segmento) segmentos,{STATS}
            from base group by cliente"""
            fallback = "total"
            tie = "cliente"
        headers = [
            m[0] for m in db.execute(f"select * from ({sql}) limit 0").description
        ]
        sort = p.sort if p.sort in headers else fallback
        direction = "desc" if p.desc else "asc"
        items = rows(
            db,
            f'select * from ({sql}) order by "{sort}" {direction} nulls last,{tie} limit 26 offset ?',
            [25 * p.page],
        )
        return {
            **groups,
            "comparison": rows(
                db,
                """select
              sum(valor*raw_days) filter(where cash_rule='Incluído')/nullif(sum(valor) filter(where cash_rule='Incluído'),0) cash,
              sum(valor*raw_days) filter(where custom_rule='Incluído')/nullif(sum(valor) filter(where custom_rule='Incluído'),0) custom,
              sum(valor*greatest(dia-emissao,0)) filter(where original_rule='Incluído')/nullif(sum(valor) filter(where original_rule='Incluído'),0) original
              from base""",
                [],
            )[0],
            "summary": summary,
            "items": items[:25],
            "more": len(items) > 25,
            "reasons": reasons,
            "updated": DEST.stat().st_mtime,
        }


class Title(BaseModel):
    query: Query | None = None
    key: str = Field(max_length=1024)


@router.post("/pmr/title")
def title(p: Title):
    with connection() as db:
        q = p.query or Query(start="1000-01", end="9999-12")
        prepare_base(db, q, p.key)
        history = rows(
            db,
            """select dia,tipo,motivo,valor,desconto_informado,peso,revisar,
        case when strftime(dia,'%Y-%m') not between ? and ? then 'Fora do período'
        else coalesce(decisao,'Fora dos filtros') end situacao,sequencia,documento,parcela,
        emissao,titulo,vencimento,contratado,coalesce(applied_days,dia-titulo) dias,filial,serie,especie,valor_titulo,valor_nf,nf,codigo,loja,
        cnpj,nome,gerente_nome,coordenador_nome,executivo_nome,regional,segmento from gold left join (select rid,situacao decisao,peso,dias applied_days from base) using(rid)
        where chave=? and rota='PMR' order by dia,sequencia,rid""",
            [q.start, q.end, p.key],
        )
        if not history:
            raise HTTPException(404)
        h = history[0]
        items = []
        if h["nf"] and h["emissao"]:
            db.execute("attach '/silver/nexus.duckdb' as cad (read_only)")
            items = rows(
                db,
                """select d2_item item,d2_cod codigo,p.Tipo produto,p.Descricao descricao,d2_quant quantidade,
            d2_um unidade,d2_total/nullif(d2_quant,0) unitario,d2_total total,d2_lotectl lote
            from read_parquet('/silver/595/*.parquet') left join cad.produtos p on d2_cod=p.Codigo
            where f2_filial=? and f2_serie=? and f2_doc=? and f2_cliente=? and f2_loja=? and f2_emissao=?
            order by d2_item""",
                [h[k] for k in ("filial", "serie", "nf", "codigo", "loja", "emissao")],
            )
        return {"history": history, "products": items}
