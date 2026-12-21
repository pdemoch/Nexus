"""Read-only PMR investigation. Run inside api. Export only to private storage."""

import argparse
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import duckdb
import xlsxwriter
from catalog import ZONE
from finance_gold import DEST, inputs


def prepare(d, start, end):
    d.read_parquet(str(DEST)).create_view("ledger")
    d.execute("attach '/silver/nexus.duckdb' as cad (read_only)")
    d.execute(
        f"""create view g as select *,dia between date '{start}' and date '{end}' as sem,
 nullif(trim(banco),'') is not null as bank,
 coalesce(rota='PMR' and situacao='Incluído',false) as ok from ledger"""
    )
    d.execute("""create view receipts as select * from g where sem and recpag='R';
 create view vl as select * from receipts where bank and tipo in ('VL','BL') and valor>0;
 create view docs as select distinct filial,serie,nf,codigo,loja,emissao from vl where rota='PMR' and nf is not null;
 create temp table items as
 select f2_filial filial,f2_serie serie,f2_doc nf,f2_cliente codigo,f2_loja loja,f2_emissao emissao,
 f2_tipo,f2_valbrut,d2_tes,d2_item,d2_cod,p.Descricao,p.Tipo as produto,d2_quant,d2_total,
 d2_cliente=f2_cliente and d2_loja=f2_loja and d2_doc=f2_doc as matches
 from read_parquet('/silver/595/*.parquet') s
 join docs b on f2_filial=b.filial and f2_serie=b.serie and f2_doc=b.nf
 and f2_cliente=b.codigo and f2_loja=b.loja and f2_emissao=b.emissao
 left join cad.produtos p on s.d2_cod=p.Codigo;
 create temp table notes as select filial,serie,nf,codigo,loja,emissao,count(*) as n,
 countif(matches is not true) as mismatch,countif(produto is null) as missing,
 string_agg(distinct f2_tipo,',') as natureza, min(f2_valbrut) as bruto
 from items group by all;
 create view trace as select v.*,n.n,n.natureza,n.mismatch,n.missing,n.bruto
 from vl v left join notes n using(filial,serie,nf,codigo,loja,emissao);
 """)
    d.execute("""create temp table marks as
with m as (select * from g where rota='PMR' and tipo in ('ES','E2','V2')),
pairs as (select m.rid,m.chave,m.tipo,m.bank,m.recpag,m.valor,m.dia,m.sequencia,
count(o.rid) candidates,min(o.tipo) origem,min(o.dia) original_day,min(o.rid) oid
from m left join g o on m.chave=o.chave and m.sequencia=o.sequencia and m.sequencia<>'' and m.valor=o.valor and o.dia<=m.dia and o.recpag='R' and o.tipo in ('CP','BA','VL','BL') and o.bank=m.bank and coalesce(o.banco,'')=coalesce(m.banco,'')
group by all)
select *, count(*) over(partition by oid) as uses from pairs;
create temp table flags as
select chave,count(*) markers, bool_and(tipo='ES' and not bank and recpag='P' and candidates=1 and origem='CP' and uses=1) cp_only, string_agg(distinct tipo,',') tipos from marks group by chave;""")
    d.execute("""create temp table cpcheck as
with b as(select g.chave,min(valor_titulo) v,
sum(case when tipo='ES' then -valor when tipo in ('CP','VL','DC','BL') then valor else 0 end) liq,
sum(if(tipo in ('JR','MT'),valor,0)) fees, sum(if(tipo='VL',desconto_informado,0)) disc,
string_agg(distinct tipo,',' order by tipo) codes
from g join flags using(chave) where cp_only group by g.chave)
select *, v-liq as diff from b;""")
    d.execute("""create temp table cases as
 select t.*,f.markers,f.tipos,f.cp_only,b.diff,b.liq,
 case when ok and cp_only then 'Incluído · estorno somente de CP' when ok then 'Incluído'
 when cp_only and situacao like 'Revisar estorno%' then
 case when diff=0 then 'ES ligado a CP · valores conferem' else 'ES ligado a CP · diferença' end
 else situacao end as finding from trace t left join flags f using(chave) left join cpcheck b using(chave);
 """)
    a = d.sql("select count(*),sum(valor) from g").fetchone()
    b = d.sql(
        "select count(*),sum(e5_valor) from read_parquet('/silver/592/*.parquet')"
    ).fetchone()
    if a != b:
        raise ValueError("SE5 mudou em relação à Gold. Aguardar publicação.")
    if (
        d.sql("select count(*),sum(valor) from vl").fetchone()
        != d.sql("select count(*),sum(valor) from cases").fetchone()
    ):
        raise ValueError("Abertura multiplicou movimentos")
    if (
        d.sql("select count(*),sum(valor) from cases where ok").fetchone()
        != d.sql("select count(*),sum(valor) from g where sem and ok").fetchone()
    ):
        raise ValueError("Base do indicador divergente")
    print("Gold", a)
    d.execute("""
        create temp table se1_check as
        select c.rid, count(s.e1_num) as registros,
        countif(s.e1_emissao=c.titulo and s.e1_valor=c.valor_titulo and
                s.e1_vencto is not distinct from c.contratado and
                s.e1_vencrea is not distinct from c.vencimento) as confere
        from cases c left join read_parquet('/silver/596/*.parquet') s
          on c.filial=s.e1_filial and c.serie=s.e1_prefixo
          and ltrim(c.documento,'0')=ltrim(s.e1_num,'0') and c.especie=s.e1_tipo
          and coalesce(c.parcela,'')=coalesce(s.e1_parcela,'')
          and c.codigo_se5=s.e1_cliente and c.loja=s.e1_loja
        where c.ok group by 1
    """)
    print(
        "SE1",
        d.sql(
            "select count(*),countif(registros=1 and confere=1) from se1_check"
        ).fetchone(),
    )
    for sql in [
        "select finding,count(*),sum(valor) from cases group by 1 order by 3 desc",
        "select natureza,count(*),sum(valor),countif(mismatch>0),countif(missing>0),countif(n is null),countif(bruto<>valor_nf) from cases where ok group by 1",
        "select count(*),countif(dias<0),countif(titulo<>emissao),countif(vinculos_se1<>1),countif(nome is null),countif(regional is null) from cases where ok",
        "select count(*),countif(produto is null),countif(matches is not true) from items",
        "select count(*),sum(valor),sum(valor*dias)/sum(valor) from cases where ok",
        "select sum(valor),count(*) from cases where ok and dias=0",
    ]:
        print(d.sql(sql).fetchall(), flush=True)


def report(d, path, start, end):
    with xlsxwriter.Workbook(
        str(path),
        {
            "constant_memory": True,
            "strings_to_formulas": False,
            "strings_to_urls": False,
        },
    ) as book:
        header = book.add_format(
            {
                "bg_color": "#102C42",
                "font_color": "#80F6D9",
                "bold": True,
                "valign": "vcenter",
            }
        )
        cash = book.add_format({"num_format": '"R$" #,##0.00;[Red]-"R$" #,##0.00;0.00'})
        dt = book.add_format({"num_format": "dd/mm/yyyy"})
        numeric = book.add_format({"num_format": "#,##0.00"})

        def sheet(name, sql):
            result = d.execute(sql)
            ws = book.add_worksheet(name)
            ws.freeze_panes(1, 2)
            ws.hide_gridlines(2)
            ws.set_row(0, 28)
            formats = []
            for j, (col, kind, *_) in enumerate(result.description):
                label = col.replace("_", " ").capitalize()
                ws.write(0, j, label, header)
                width = (
                    49
                    if col
                    in (
                        "finding",
                        "nome",
                        "situacao",
                        "origem",
                        "descricao",
                        "nome_se5",
                        "decisao",
                    )
                    else 22
                )
                ws.set_column(j, j, max(width, len(label) + 4))
                formats.append(
                    dt
                    if str(kind) == "DATE"
                    else cash
                    if str(kind).startswith("DECIMAL") and col != "d2_quant"
                    else numeric
                    if str(kind) == "DOUBLE" or col == "d2_quant"
                    else None
                )
            i = 0
            while batch := result.fetchmany(2048):
                for row in batch:
                    i += 1
                    for j, value in enumerate(row):
                        if isinstance(value, Decimal):
                            value = float(value)
                        if isinstance(value, bool):
                            value = "Sim" if value else "Não"
                        if value is not None:
                            ws.write(i, j, value, formats[j])
            ws.autofilter(0, 0, max(1, i), len(formats) - 1)
            print(name, i, flush=True)

        ws = book.add_worksheet("Leitura")
        ws.set_column(0, 0, 28)
        ws.set_column(1, 1, 113)
        ws.hide_gridlines(2)
        wrap = book.add_format({"text_wrap": True, "valign": "vcenter"})
        for i, (title, txt) in enumerate(
            [
                (
                    "NEXUS   /   PMR",
                    f"Auditoria local · {start:%d/%m/%Y} a {end:%d/%m/%Y} · uso interno",
                ),
                (
                    "Base",
                    f"Gold publicada em {datetime.fromtimestamp(DEST.stat().st_mtime, ZONE):%d/%m/%Y %H:%M}. SE5 inteira no inventário. Demais abas pelo período do recebimento, salvo indicação.",
                ),
                (
                    "Baixas",
                    "Somente VL e BL positivas com banco e R. Bruto antes dos estornos. O peso oficial está em Incluído. Não somar registros de abas diferentes.",
                ),
                (
                    "Escopo de produtos",
                    "Baixas de notas não confirmadas como normais ou com itens fora de PA e ME. Verificar os itens e a TES. Notas mistas sem rateio.",
                ),
                (
                    "Prazos",
                    "Dias corridos desde a emissão SE1. Valor recebido pondera a média. Apenas os pesos oficiais publicados na Gold entram no prazo.",
                ),
                (
                    "Hipótese ES × CP",
                    "Estorno P sem banco e uma só compensação R anterior ou no mesmo dia com mesmo título, sequência e valor. Exige par único nos dois sentidos. Não prova o vínculo contábil.",
                ),
                (
                    "Conferência",
                    "VL e BL + CP + DC menos ES em todo o histórico do título. Diferença é valor do título menos essa soma. Não equivale a saldo em aberto.",
                ),
                (
                    "Notas e itens",
                    "Abertura fiscal em separado para evitar repetir dinheiro. Produtos pelo cadastro 152. Vincule filial, série, nota, cliente, loja e emissão.",
                ),
                (
                    "Transferências",
                    "Confronto R e P por tipo, filial, dia, documento e valor. Igualdade de grupos não prova um par individual. DH exige histórico e natureza da origem.",
                ),
                (
                    "Privacidade",
                    "Documento de uso interno. Não enviar a repositórios públicos. Os identificadores de movimento valem para esta versão da Gold.",
                ),
            ]
        ):
            ws.set_row(i, 45)
            ws.write(i, 0, title, header)
            ws.write(i, 1, txt, wrap)
        sheet(
            "Inventário SE5",
            """select year(dia) ano,recpag,tipo,bank com_banco,count(*) movimentos,sum(valor) soma_registros,
  countif(ok) no_pmr,sum(valor) filter(where ok) valor_pmr from g group by all order by 1,2,3,4""",
        )
        sheet(
            "Entradas",
            """select tipo,motivo,especie,bank com_banco,count(*) movimentos,sum(valor) soma_registros,
  countif(vinculos_se1=1) com_se1,countif(rota='PMR' and nf is not null) com_nf,countif(ok) no_pmr,sum(valor) filter(where ok) valor_pmr from receipts group by all order by 6 desc""",
        )
        sheet(
            "Vínculos SE1",
            """select c.rid,c.filial,c.serie,c.documento,c.parcela,c.codigo_se5,c.loja,c.especie,c.titulo,c.contratado vencimento_cadastrado,c.vencimento vencimento_real,
            s.registros,s.confere from cases c join se1_check s using(rid) order by c.rid""",
        )
        sheet(
            "Escopo de produtos",
            """with profile as (
            select filial,serie,nf,codigo,loja,emissao,
                string_agg(distinct d2_tes,', ' order by d2_tes) tes,
                string_agg(distinct descricao,', ' order by descricao)
                  filter(where produto not in ('PA','ME')) as outros_itens
            from items group by all)
            select rid,nome,codigo,loja,filial,serie,nf,parcela,emissao,dia,valor,dias,
              natureza as tipo_nf,produtos,tes,outros_itens,
              case when natureza is distinct from 'N' then 'Verificar tipo fiscal'
                   when missing>0 or n is null then 'Verificar cadastro'
                   else 'Verificar tipos de produto' end as decisao
            from cases left join profile using(filial,serie,nf,codigo,loja,emissao)
            where (ok or situacao like 'Nota %') and (natureza is distinct from 'N' or missing>0 or n is null or
                     coalesce(produtos,'') not in ('PA','ME','ME|PA'))
            order by valor desc""",
        )
        sheet(
            "Pontualidade",
            """select strftime(dia,'%Y-%m') mes,
             case when vencimento is null then 'Sem vencimento' when dia<vencimento then 'Antes do vencimento real' when dia=vencimento then 'No vencimento real' else 'Após vencimento real' end situacao,
             count(*) baixas,sum(valor) montante,sum(dias*valor)/sum(valor) prazo_dias,sum((dia-vencimento)*valor)/sum(valor) desvio_dias
             from cases where ok group by all order by mes,situacao""",
        )
        sheet(
            "Perfis de recebimento",
            """select filial,serie,especie,banco,tipo,motivo,classe,ok incluido,count(*) movimentos,sum(valor) soma_registros
             from receipts group by all order by 10 desc""",
        )
        sheet(
            "Clientes",
            """select nome,codigo,loja,regional,canal,gerente_nome,coordenador_nome,executivo_nome,
             count(*) baixas,count(distinct chave) titulos,sum(valor) montante,sum(dias*valor)/sum(valor) prazo_dias
             from cases where ok group by all order by montante desc""",
        )
        sheet(
            "Composição",
            """select finding,count(*) baixas,count(distinct chave) titulos_com_chave,sum(valor) montante,
  sum(valor*dias) filter(where ok)/sum(valor) filter(where ok) as prazo_oficial_dias from cases group by all order by 4 desc""",
        )
        sheet(
            "Prazos",
            """select coalesce(mes,'Total') as periodo,count(*) baixas,sum(valor) montante,sum(valor*dias)/sum(valor) prazo_dias
  from (select *,strftime(dia,'%Y-%m') mes from cases where ok)
  group by grouping sets ((mes),()) order by 1""",
        )
        sheet(
            "Baixas",
            """select rid,finding,valor,ok incluido,dia,dias,banco,tipo,motivo,especie,filial,serie,documento,parcela,sequencia,
  codigo_se5,fornecedor_se5,loja,nome_se5,classe,vinculos_se1,vinculos_se2,titulo,valor_titulo,contratado vencimento_cadastrado,vencimento vencimento_real,
  nf,emissao,natureza,valor_nf,n itens,mismatch itens_divergentes,missing sem_produto,produtos,regional,canal,gerente_nome,coordenador_nome,executivo_nome
  from cases order by ok,dia,rid""",
        )
        sheet(
            "Estornos",
            """select rid,documento,filial,serie,codigo,loja,parcela,nome,dia,valor,sequencia,tipos,markers marcadores,cp_only somente_cp,
  valor_titulo,liq soma_conferida,diff diferenca,finding from cases where markers>0 order by nome,documento,dia""",
        )
        sheet(
            "Histórico dos títulos",
            """select g.rid,g.documento,g.filial,g.serie,g.codigo,g.loja,g.parcela,g.dia,g.tipo,g.motivo,g.sequencia,g.recpag,g.banco,g.valor,g.situacao,
  g.estornado_por,g.estorna,g.tipo_estornado,m.candidates candidatos,m.origem,m.oid movimento_origem,m.original_day data_origem
  from g left join marks m using(rid) where g.chave in (select chave from cases where markers>0) order by g.chave,g.dia,g.sequencia,g.tipo""",
        )
        sheet(
            "Outros movimentos R",
            """select rid,dia,tipo,motivo,especie,valor,banco,filial,serie,documento,parcela,sequencia,codigo_se5,fornecedor_se5,loja,nome_se5,classe,situacao from receipts where not (bank and tipo in ('VL','BL') and valor>0) order by tipo,dia""",
        )
        sheet(
            "TR e TE",
            """select tipo,dia,filial,documento,valor,countif(recpag='R') entradas,countif(recpag='P') saidas,
  string_agg(banco,',') filter(where recpag='R') bancos_entrada,string_agg(banco,',') filter(where recpag='P') bancos_saida
  from g where sem and tipo in ('TR','TE') group by all order by tipo,dia""",
        )
        sheet(
            "Itens fiscais",
            """select filial,serie,nf,codigo,loja,emissao,f2_tipo,d2_item,d2_cod,descricao,produto,d2_quant,d2_total,matches chave_confere from items order by filial,serie,nf,d2_item""",
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("start", type=date.fromisoformat)
    parser.add_argument("end", type=date.fromisoformat)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.end < args.start or args.output.suffix != ".xlsx":
        parser.error("Revise datas e caminho XLSX")
    before = inputs()
    version = DEST.stat().st_mtime_ns
    with duckdb.connect(
        config={
            "threads": 1,
            "memory_limit": "750MB",
            "temp_directory": "/tmp/pmr-audit",
        }
    ) as d:
        prepare(d, args.start, args.end)
        if before != inputs() or version != DEST.stat().st_mtime_ns:
            raise ValueError("A publicação mudou durante a leitura")
        report(d, args.output, args.start, args.end)
        if version != DEST.stat().st_mtime_ns:
            raise ValueError("Atualizar auditoria após nova publicação")


if __name__ == "__main__":
    main()
