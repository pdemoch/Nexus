"""Painéis PMR e PMP. As agregações são feitas sobre as baixas, nunca sobre itens."""

from calendar import monthrange
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from finance_api import analytical_view, rows
from finance_audit import INTERNAL_CODE, OPERATIONAL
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
    model_config = {"extra": "forbid"}
    start: str = Field(pattern=MONTH)
    end: str = Field(pattern=MONTH)
    filters: dict[str, list[str]] = Field(default_factory=dict, max_length=16)
    search: str = Field("", max_length=100)
    client: str | None = Field(None, max_length=512)
    sort: str = ""
    desc: bool = True
    page: int = Field(0, ge=0, le=100000)
    excel: bool = False


def connection(pay=False):
    if not DEST.exists():
        raise HTTPException(503)
    db = duckdb.connect(config={"threads": 1, "memory_limit": "280MB"})
    if pay:
        db.read_parquet(str(DEST)).create_view("ledger")
        db.execute(f"""create view movimentos as select * replace(
            fornecedor_se5 as codigo_se5, fornecedor_nome_se5 as nome_se5,
            vinculos_se2 as vinculos_se1,
            produtos as regional, filial as segmento,
            null as gerente_nome, null as coordenador_nome, null as executivo_nome,
            null as status_cliente, null as canal
        ) from ledger where fornecedor_se5 is distinct from '{INTERNAL_CODE}' and (rota='PMP' or (rota is null and fornecedor_nome_se5 is not null
            and nullif(trim(codigo_se5),'') is null));
        create view gold as select * from movimentos where rota='PMP'""")
    else:
        analytical_view(db)
    return db


class Lookup(BaseModel):
    regions: list[str] = Field(default_factory=list, max_length=5000)
    start: str = Field("1000-01", pattern=MONTH)
    end: str = Field("9999-12", pattern=MONTH)
    term: str = Field(min_length=3, max_length=100)


@router.post("/pmr/clients")
def clients(p: Lookup):
    return _clients(p, False)


@router.post("/pmp/clients")
def payment_clients(p: Lookup):
    return _clients(p, True)


def _clients(p: Lookup, pay):
    with connection(pay) as db:
        return rows(
            db,
            """
           select distinct nome,cnpj from gold where rota=? and nome is not null and situacao='Incluído'
           and strftime(dia,'%Y-%m') between ? and ?
           and (len(?::varchar[])=0 or list_contains(?::varchar[],coalesce(nullif(regional,''),'Sem cadastro')))
           and contains(lower(concat_ws(' ',nome,cnpj,codigo)),lower(?))
           order by nome,cnpj limit 15""",
            ["PMP" if pay else "PMR", p.start, p.end, p.regions, p.regions, p.term],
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
PARTY = "cliente,cnpj,codigo,loja,regional,segmento,status_cliente,gerente_nome,coordenador_nome,executivo_nome,"
DETAIL = (
    "select "
    + PARTY
    + """
filial,serie,coalesce(nf,documento) nota,parcela,emissao,titulo,valor_titulo,valor_nf,contratado,vencimento,dia,valor,peso,
case when peso is not null then dias end realizado,vencimento-inicio_prazo venc,contratado-inicio_prazo previsto,
dia-vencimento atraso,produtos,especie,tipo,motivo,situacao,sequencia"""
)


def export(db, pay):
    temp = TemporaryDirectory()
    try:
        path = Path(temp.name) / ("PMP.xlsx" if pay else "PMR.xlsx")
        columns = DETAIL
        if pay:
            columns = columns.replace(
                PARTY,
                "cliente as fornecedor,cnpj,codigo,loja,",
            )
        else:
            columns += ",banco,recpag,nota_normal,itens_comerciais"
        cur = db.execute(columns + " from base order by dia,rid")
        write_book(
            path,
            cur,
            [
                {
                    "name": m[0] if pay else {
                        "contratado": "vencimento_cadastrado",
                        "vencimento": "vencimento_real",
                        "previsto": "dias_ate_vencimento_cadastrado",
                        "venc": "dias_ate_vencimento_real",
                        "atraso": "dias_apos_vencimento_real",
                    }.get(m[0], m[0]),
                    "type": str(m[1]),
                }
                for m in cur.description
            ],
            "silver",
        )
        return FileResponse(
            path,
            filename=path.name,
            headers={"Cache-Control": "no-store"},
            background=BackgroundTask(temp.cleanup),
        )
    except Exception:
        temp.cleanup()
        raise


def prepare_base(db, p: Query, key=None, audit=False, pay=False):
    route = "PMP" if pay else "PMR"
    start = date.fromisoformat(p.start + "-01")
    end = date.fromisoformat(p.end + "-01")
    end = end.replace(day=monthrange(end.year, end.month)[1])
    if end < start:
        raise HTTPException(422)
    args = [start, end, p.search]
    where = """dia between ? and ? and contains(lower(concat_ws(' ',nome,cnpj,codigo,documento,nf)),lower(?))"""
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
    if not pay and not audit and not p.excel:
        # Usar o livro completo, inclusive transferências removidas da visão oficial.
        db.execute(f"""create temp table referencia_pmr as
            select tipo,peso_original as peso,dias_original as dias
            from ledger where peso_original is not null and {where}""", args)
    source = "gold"
    if audit:
        # Atribuição pelo cadastro oficial do código e loja da SE5.
        # Pendências mantêm a chave nula e nunca recebem peso.
        db.execute(f"""create temp view auditoria as select * replace(
            codigo_se5 as codigo, nome_se5 as nome,
            case when rota is null then classe
                 when situacao='Incluído' and (nullif(trim(nf),'') is null or emissao is null)
                 then 'Sem nota fiscal' else situacao end as situacao,
            case when rota is null then null else titulo end as titulo,
            case when rota is null then null else vencimento end as vencimento,
            case when rota is null then null else emissao end as emissao,
            case when rota is null then null else nf end as nf,
            case when rota is null then null else valor_titulo end as valor_titulo,
            case when rota is null then null else contratado end as contratado
        ) from movimentos where rota='{route}' or (rota is null and nome_se5 is not null)""")
        source = "auditoria"
    else:
        where = f"rota='{route}' and " + where
    db.execute(
        f"""create temp table base as
        select *,{name} cliente,{"emissao" if pay else "titulo"} inicio_prazo,
               case when situacao='Incluído' then valor end peso
        from {source} where {where}""",
        args,
    )
    return start, end


def page_rows(db, p, sql, fallback, tie, args):
    headers = [
        m[0] for m in db.execute(f"select * from ({sql}) limit 0", args).description
    ]
    sort = p.sort if p.sort in headers else fallback
    direction = "desc" if p.desc else "asc"
    items = rows(
        db,
        f'select * from ({sql}) order by "{sort}" {direction} nulls last,{tie} limit 26 offset ?',
        [*args, 25 * p.page],
    )
    return {"items": items[:25], "more": len(items) > 25}


class Breakdown(BaseModel):
    tipo: str | None
    motivo: str | None
    especie: str | None
    included: bool


class Dossier(Query):
    client: str = Field(min_length=1, max_length=512)
    group: Breakdown | None = None


@router.post("/pmr/dossier")
def dossier(p: Dossier):
    return _dossier(p, False)


@router.post("/pmp/dossier")
def payment_dossier(p: Dossier):
    return _dossier(p, True)


def _dossier(p: Dossier, pay):
    with connection(pay) as db:
        start, end = prepare_base(db, p, audit=True, pay=pay)
        if p.group:
            g = p.group
            sql = (
                DETAIL
                + """,chave,rid,documento,classe,vinculos_se1,desconto_informado
                from base where tipo is not distinct from ?
                and motivo is not distinct from ? and especie is not distinct from ?
                and (peso is not null)=?"""
            )
            return page_rows(
                db, p, sql, "dia", "rid", [g.tipo, g.motivo, g.especie, g.included]
            )
        summary = rows(
            db,
            f"""select {STATS},count(*) registros,
            countif(chave is null) pendentes,
            count(distinct chave) filter(where peso is not null) titulos,
            count(distinct (filial,serie,nf,codigo,loja)) filter(where peso is not null) notas
            from base""",
            [],
        )[0]
        groups = rows(
            db,
            """select tipo,motivo,especie,peso is not null as included,
            count(*) quantidade, sum(valor) bruto,sum(peso) recebido,
            countif(chave is null) pendentes,
            countif(chave is null and coalesce(vinculos_se1,0)=0) sem_titulo,
            countif(chave is null and vinculos_se1>1) varios_titulos,
            string_agg(distinct situacao,' · ' order by situacao) decisoes
            ,countif(tipo in ('JR','MT') and chave is not null
                and nullif(sequencia,'') is not null and baixas=1) com_baixa
            from (select *, count(peso) over(partition by chave,dia,sequencia) baixas from base)
            group by all order by included desc,bruto desc,tipo,motivo,especie""",
            [],
        )
        return {
            "summary": summary,
            "groups": groups,
            "banks": None if pay else bank_breakdown(db, p, start, end, pay),
        }


@router.post("/pmr")
def pmr(p: Query):
    return _pmr(p, False)


@router.post("/pmp")
def payment_pmr(p: Query):
    return _pmr(p, True)


def bank_breakdown(db, p, start, end, pay):
    """Unfiltered totals follow the bank direction even without a linked title."""
    scoped = bool(p.client or p.search or any(p.filters.values()))
    source = "base" if scoped else "ledger"
    groups = rows(
        db,
        f"""
        with payments as (
            select trim(banco) as bank, valor,
                   situacao='Incluído' and rota=? as eligible,
                   case when especie='FT' and situacao='Revisar nota de entrada'
                        then 'Fatura FT sem nota de entrada confirmada'
                        else coalesce(situacao,'Sem classificação') end as reason
            from {source}
            where dia between ? and ? and tipo in ('VL','BL') and valor>0
              and nullif(trim(banco),'') is not null and recpag=?
        )
        select bank,reason,count(*) as movements,sum(valor) as gross,
               sum(if(eligible,valor,0)) as included,
               sum(if(eligible,0,valor)) as excluded
        from payments group by bank,reason order by gross desc,bank,reason
        """,
        ["PMP" if pay else "PMR", start, end, "P" if pay else "R"],
    )
    totals = {"movements": 0, "gross": 0, "included": 0, "excluded": 0}
    banks = {}
    for row in groups:
        bank = banks.setdefault(row["bank"], {**dict.fromkeys(totals, 0), "reasons": []})
        for field in totals:
            bank[field] += row[field]
            totals[field] += row[field]
        if row["excluded"]:
            bank["reasons"].append(row)
    return {
        "scoped": scoped,
        "totals": totals,
        "banks": sorted(
            ({"code": code, **values} for code, values in banks.items()),
            key=lambda item: item["gross"],
            reverse=True,
        ),
    }


def compare_receipts(db):
    return rows(db, """
        with receipts as (
            select tipo,peso,dias,true as original from referencia_pmr
            union all
            select tipo,peso,dias,false from base
        ), classified as (
            select *,case when tipo in ('VL','BL') then 'cash'
                          when tipo='CP' then 'compensation'
                          when tipo='DC' then 'discount'
                          when tipo in ('JR','MT') then 'fees'
                          else 'other' end as category from receipts
        )
        select coalesce(category,'total') as category,
               coalesce(sum(peso) filter(original),0) as previous,
               coalesce(sum(peso) filter(not original),0) as current_value,
               sum(peso*dias) filter(original)/nullif(sum(peso) filter(original),0) as previous_days,
               sum(peso*dias) filter(not original)/nullif(sum(peso) filter(not original),0) as current_days
        from classified group by grouping sets ((category),())
    """, [])


def _pmr(p: Query, pay):
    with connection(pay) as db:
        start, end = prepare_base(db, p, pay=pay)
        banks = None if p.excel else bank_breakdown(db, p, start, end, pay)
        # A consulta do título preserva o histórico completo.
        db.execute("delete from base where peso is null")
        if p.excel:
            return export(db, pay)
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
        if not pay:
            groups["comparison"] = compare_receipts(db)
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
        return {
            **groups,
            "banks": banks,
            "region_options": [
                v[0]
                for v in db.execute(
                    """
                select distinct coalesce(nullif(regional,''),'Sem cadastro')
                from gold where rota=? and situacao='Incluído' and dia between ? and ?
                order by 1""",
                    ["PMP" if pay else "PMR", start, end],
                ).fetchall()
            ],
            "summary": summary,
            **page_rows(db, p, sql, fallback, tie, []),
            "reasons": reasons,
            "updated": DEST.stat().st_mtime,
        }


class Title(BaseModel):
    query: Query | None = None
    key: str = Field(max_length=1024)


@router.post("/pmr/title")
def title(p: Title):
    return _title(p, False)


@router.post("/pmp/title")
def payment_title(p: Title):
    return _title(p, True)


def reconcile_title(history):
    """Conferência do título inteiro. Nunca acrescenta peso ao indicador."""
    from decimal import Decimal

    zero = Decimal(0)

    def total(*codes):
        return sum(
            (
                Decimal(str(r["valor"]))
                for r in history
                if r["tipo"] in codes and r["valor"] is not None
            ),
            zero,
        )

    title = history[0]["valor_titulo"]
    payments = [
        r for r in history if r["tipo"] in ("VL", "BL") and r["motivo"] != "CMP"
        and (r["banco"] or "").strip() and r["recpag"] == "P"
    ]
    fees = [r for r in history if r["tipo"] in ("JR", "MT")]

    def paired(fee):
        return (
            fee["sequencia"] not in (None, "")
            and sum(
                p["dia"] == fee["dia"]
                and p["sequencia"] == fee["sequencia"]
                and (p["valor"] or 0) > 0
                for p in payments
            )
            == 1
        )

    matched = all(paired(fee) for fee in fees)
    interest, fine = total("JR"), total("MT")
    paid = sum(
        (Decimal(str(p["valor"])) for p in payments if p["valor"] is not None), zero
    )
    compensation, discount = total("CP"), total("DC")
    reliable = (
        title is not None
        and paid > 0
        and matched
        and all(
            not r["revisar"]
            and r["tipo"] in ("VL", "BL", "CP", "DC", "JR", "MT")
            and r["valor"] is not None
            and (r["valor"] > 0 or (r["valor"] == 0 and r["tipo"] in ("VL", "BL")))
            for r in history
        )
        and len(payments) == sum(r["tipo"] in ("VL", "BL") for r in history)
    )
    expected = (
        Decimal(str(title)) + interest + fine - compensation - discount
        if reliable
        else None
    )
    return {
        "juros": interest,
        "multa": fine,
        "baixas": paid,
        "compensacoes": compensation,
        "descontos": discount,
        "diferenca": expected - paid if reliable else None,
        "com_encargos": bool(fees),
        "conciliado": reliable and abs(expected - paid) < Decimal("0.005"),
    }


def title_totals(history, pay):
    """Only published weights count toward the selected period."""
    from decimal import Decimal

    zero = Decimal(0)
    included = sum((Decimal(str(x["peso"])) for x in history if x["peso"] is not None), zero)
    if pay:
        return {"included": included}

    paid = compensation = discount = zero
    for row in history:
        if row.get("estornado_por") is not None:
            continue
        value = Decimal(str(row["valor"] or 0))
        kind = row["tipo"]
        if kind in ("VL", "BL") and value > 0 and row["motivo"] != "CMP" and (row["banco"] or "").strip() and row["recpag"] == "R":
            paid += value
        elif kind == "CP" or (kind == "BA" and row["motivo"] == "CMP"):
            compensation += value
        elif kind == "DC":
            discount += value
    original = history[0]["valor_titulo"]
    return {
        "included": included,
        "paid": paid,
        "compensation": compensation,
        "discount": discount,
        "balance": None if original is None else Decimal(str(original)) - paid - compensation - discount,
    }


def _title(p: Title, pay):
    with connection(pay) as db:
        q = p.query or Query(start="1000-01", end="9999-12")
        prepare_base(db, q, p.key, audit=True, pay=pay)
        history = rows(
            db,
            """select dia,tipo,motivo,valor,desconto_informado,peso,revisar,banco,recpag,estornado_por,estorna,tipo_estornado,nota_normal,itens_comerciais,
        case when strftime(dia,'%Y-%m') not between ? and ? then 'Fora do período'
        else coalesce(decisao,'Fora dos filtros') end situacao,sequencia,documento,parcela,
        emissao,titulo,vencimento,contratado,coalesce(applied_days,dias) dias,filial,serie,especie,valor_titulo,valor_nf,nf,codigo,loja,
        cnpj,nome,gerente_nome,coordenador_nome,executivo_nome,regional,segmento from movimentos left join (select rid,situacao decisao,peso,dias applied_days from base) using(rid)
        where chave=? and rota=? order by dia,sequencia,rid""",
            [q.start, q.end, p.key, "PMP" if pay else "PMR"],
        )
        if not history:
            raise HTTPException(404)
        h = history[0]
        items = []
        if h["nf"] and h["emissao"]:
            db.execute("attach '/silver/nexus.duckdb' as cad (read_only)")
            items = rows(
                db,
                f"""select d1_item item,d1_cod codigo,d1_tp produto,coalesce({OPERATIONAL},false) operacional,p.Descricao descricao,d1_quant quantidade,
            d1_um unidade,d1_total/nullif(d1_quant,0) unitario,d1_total total,d1_lotectl lote
            from read_parquet('/silver/589/*.parquet') left join cad.produtos p on d1_cod=p.Codigo
            where f1_filial=? and f1_serie=? and f1_doc=? and f1_fornece=? and f1_loja=? and f1_emissao=?
            order by d1_item"""
                if pay
                else """select d2_item item,d2_cod codigo,p.Tipo produto,p.Descricao descricao,d2_quant quantidade,
            d2_um unidade,d2_total/nullif(d2_quant,0) unitario,d2_total total,d2_lotectl lote
            from read_parquet('/silver/595/*.parquet') left join cad.produtos p on d2_cod=p.Codigo
            where f2_filial=? and f2_serie=? and f2_doc=? and f2_cliente=? and f2_loja=? and f2_emissao=?
            order by d2_item""",
                [h[k] for k in ("filial", "serie", "nf", "codigo", "loja", "emissao")],
            )
        return {
            "history": history,
            "products": items,
            "totals": title_totals(history, pay),
            "reconciliation": reconcile_title(history) if pay else None,
        }
