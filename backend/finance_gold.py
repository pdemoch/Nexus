"""Gold financeira local. Uma linha por movimento, sem atribuição por rateio."""

import json
import time
from pathlib import Path

import duckdb
from finance_audit import INTERNAL_CODE, SOURCES, inventory, policy_views, prepare

DEST = Path("/gold/financeiro.parquet")
CAT = Path("/silver/nexus.duckdb")


def inputs():
    return {**inventory(), CAT: CAT.stat().st_mtime_ns}


def link_reversals(db):
    """Pair only unique, dated SE5 reversals within the same receivable."""
    db.execute("""
        create temp table reversal_pairs as
        with candidates as (
            select e.rid reversal_id, o.rid original_id, o.tipo original_type,
                   count(*) over (partition by e.rid) originals,
                   count(*) over (partition by o.rid) reversals
            from base e join base o
              on e.chave=o.chave and e.sequencia=o.sequencia and e.valor=o.valor
              and e.dia>=o.dia
            where e.rota='PMR' and o.rota='PMR' and e.tipo='ES'
              and e.recpag='P' and o.recpag='R' and e.valor>0
              and nullif(trim(e.sequencia),'') is not null
              and ((o.tipo in ('CP','BA') and nullif(trim(e.banco),'') is null
                    and nullif(trim(o.banco),'') is null)
                or (o.tipo in ('VL','BL') and nullif(trim(e.banco),'') is not null
                    and e.banco=o.banco))
        )
        select reversal_id,original_id,original_type from candidates
        where originals=1 and reversals=1
    """)


def original_receipts(db):
    """Reconstitui a lógica anterior sobre a mesma Silver, antes dos filtros do painel."""
    db.execute("""
        create temp table original_receipts as
        with candidates as (
            select rid, tipo, valor-coalesce(desconto_informado,0) liquido,
                   greatest(dia-data_nf_comparativo,0) dias_original,
                   bool_or(tipo in ('ES','E2')) over (
                       partition by filial,serie,documento,coalesce(parcela,''),especie,
                                    fornecedor_se5,loja,sequencia
                   ) estorno
            from base
            where especie='NF' and data_nf_comparativo is not null and dia is not null
              and valor>coalesce(desconto_informado,0)
        )
        select rid,liquido peso_original,dias_original from candidates
        where tipo='VL' or estorno is not true
    """)


def build():
    state = json.loads(Path("/silver/reports.json").read_text())
    if any(str(r) not in state or state[str(r)]["errors"] for r in SOURCES):
        raise ValueError("Silver incompleta")
    before = inputs()
    tmp = DEST.with_suffix(".partial")
    with duckdb.connect(
        config={"threads": 1, "memory_limit": "850MB", "temp_directory": "/tmp/finance"}
    ) as db:
        for r in SOURCES:
            db.execute(
                f"create view s{r} as select * from read_parquet('/silver/{r}/*.parquet')"
            )
        db.execute("attach '/silver/nexus.duckdb' as cad (read_only)")
        # Never replace a complete published series with a partial migration.
        if db.sql("""
            select 1 from s592 group by referencia
            having count(e5_banco)=0 and count(e5_recpag)=0 limit 1
        """).fetchone():
            raise ValueError("Histórico SE5 aguardando reextração bancária")
        prepare(db)
        policy_views(db)
        db.execute("""
        create temp table base as
        with status_cgc as (
            select a1_cgc,case when bool_or(h.bloqueado='INATIVO') then 'INATIVO'
             when bool_or(h.bloqueado='ATIVO') then 'ATIVO' else 'SEM STATUS' end as status_cliente
            from cad.clientes cc left join cad.hierarquia_comercial h on cc.a1_cod=h.cod and cc.a1_loja=h.loja
            where nullif(a1_cgc,'') is not null group by 1)
        select a.rid,a.e5_data dia,a.e5_banco banco,a.e5_recpag recpag,a.e5_valor valor,a.e5_vldesco desconto_informado,a.e5_tipodoc tipo,a.e5_motbx motivo,
        a.e5_numero documento,a.e5_filial filial,a.e5_prefixo serie,a.e5_tipo especie,
        a.e5_parcela parcela,a.e5_loja loja,a.e5_seq sequencia,a.tratamento,a.classe,
        r.invoice_date data_nf_comparativo,a.e5_cliente codigo_se5,c.a1_nome nome_se5,r.copies vinculos_se1,
        a.e5_clifor fornecedor_se5,f.a2_nome fornecedor_nome_se5,p.copies vinculos_se2,
        case when a.classe='Somente receber' then 'PMR' when a.classe='Somente pagar' then 'PMP' end rota,
        case when rota='PMR' then a.e5_cliente else a.e5_clifor end codigo,
        case when rota='PMR' then c.a1_nome else f.a2_nome end nome,
        case when rota='PMR' then r.issued else p.issued end emissao,
        case when rota='PMR' then r.opened else p.opened end titulo,
        case when rota='PMR' then r.actual_due else p.actual_due end vencimento,
        case when rota='PMP' then f.a2_cgc else c.a1_cgc end cnpj,c.segmento,h.regional,h.canal,h.gerente_nome,h.coordenador_nome,h.executivo_nome,
        coalesce(sc.status_cliente,'SEM STATUS') status_cliente,
        case when rota='PMP' then p.due_date else r.due_date end contratado,
        case when rota='PMP' then p.title_value else r.title_value end valor_titulo,
        case when rota='PMP' then p.gross else r.gross end valor_nf,
        case when rota='PMP' then p.invoice_number else r.invoice_number end nf,
        case when rota is not null then to_json([rota,filial,serie,doc(documento),especie,coalesce(parcela,''),codigo,loja]) end chave
        from financial_review a join receber r using(rid) join pagar p using(rid)
        left join cad.clientes c on a.e5_cliente=c.a1_cod and a.e5_loja=c.a1_loja
        left join cad.hierarquia_comercial h on c.a1_cod=h.cod and c.a1_loja=h.loja
        left join status_cgc sc on sc.a1_cgc=c.a1_cgc
        left join cad.fornecedores f on a.e5_clifor=f.a2_cod and a.e5_loja=f.a2_loja
        """)
        db.execute("""
        create temp table tipos_nf as
          select 'PMR' as destino, f2_filial, f2_serie, f2_doc, f2_cliente, f2_loja, f2_emissao,
          bool_and(coalesce(f2_tipo='N',false)) normal,
          bool_and(coalesce(p.Tipo in ('PA','ME'),false)) comercial,
          string_agg(distinct coalesce(nullif(p.Tipo,''),'Sem cadastro'),'|' order by coalesce(nullif(p.Tipo,''),'Sem cadastro')) produtos
          from s595 left join cad.produtos p on d2_cod=p.Codigo group by all
          union all
          select 'PMP',f1_filial,f1_serie,f1_doc,f1_fornece,f1_loja,f1_emissao,null,null,
          string_agg(distinct d1_tp,'|' order by d1_tp) from s589 group by all
        """)
        link_reversals(db)
        original_receipts(db)
        db.execute(f"""
        copy (
          with risco as (
            select distinct chave from base b left join reversal_pairs p on b.rid=p.reversal_id
            where b.tipo in ('ES','E2','V2') and chave is not null and p.reversal_id is null
          )
          select b.* exclude(data_nf_comparativo),old.peso_original,old.dias_original,t.produtos,t.normal nota_normal,t.comercial itens_comerciais,orig.reversal_id estornado_por,rev.original_id estorna,
            rev.original_type tipo_estornado,risco.chave is not null revisar,dia-(case when b.rota='PMR' then titulo else emissao end) dias,
            case when orig.reversal_id is not null then 'Lançamento estornado'
                 when rev.original_id is not null then 'Estorno de '||rev.original_type
                 when tratamento not in ('Candidato PMR','Candidato PMP') then tratamento
                 when risco.chave is not null then 'Revisar estorno ou carteira descontada'
                 when emissao is null or dias is null or dias<0 then 'Revisar emissão'
                 when b.rota='PMR' and t.normal is not true then 'Nota de saída sem tipo normal confirmado'
                 when b.rota='PMR' and t.comercial is not true then 'Nota com itens fora de PA e ME ou sem cadastro'
                 else 'Incluído' end situacao
          from base b left join risco on b.chave=risco.chave
          left join original_receipts old on b.rid=old.rid
          left join reversal_pairs orig on b.rid=orig.original_id
          left join reversal_pairs rev on b.rid=rev.reversal_id
          left join tipos_nf t on b.rota=t.destino and b.filial=t.f2_filial and b.serie=t.f2_serie
          and b.nf=t.f2_doc and b.codigo=t.f2_cliente and b.loja=t.f2_loja and b.emissao=t.f2_emissao
        ) to '{tmp}' (format parquet,compression zstd)
        """)
        expected = db.sql("select count(*),sum(e5_valor) from m").fetchone()
        check = db.execute(
            f"""select count(*),sum(valor),count(distinct rid),
          countif(situacao='Incluído' and (codigo='{INTERNAL_CODE}' or tipo not in ('VL','BL') or motivo='CMP'
          or nullif(trim(banco),'') is null or recpag is distinct from if(rota='PMR','R','P')
          or (rota='PMR' and (nota_normal is not true or itens_comerciais is not true))
          or revisar or estornado_por is not null or dias is null or dias<0 or valor<=0 or rota is null))
          from read_parquet(?)""",
            [str(tmp)],
        ).fetchone()
        if check != (*expected, expected[0], 0) or inputs() != before:
            raise ValueError("Reconciliação pendente ou Silver em atualização")
    tmp.replace(DEST)
    print("Gold conciliada", check[0], flush=True)
    return before


if __name__ == "__main__":
    last = None
    while True:
        try:
            if inputs() != last or not DEST.exists():
                last = build()
        except (ValueError, OSError, duckdb.Error, KeyError) as exc:
            print("Gold aguardando publicação", type(exc).__name__, flush=True)
        time.sleep(300)
