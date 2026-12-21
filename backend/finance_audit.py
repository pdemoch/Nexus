"""Read-only finance profiling. No eligibility or allocation is inferred."""

from pathlib import Path

import duckdb
import xlsxwriter

OPERATIONAL_TYPES = ("PA", "ME", "MP", "EM", "PP", "SI")
OPERATIONAL = f"d1_tp in {OPERATIONAL_TYPES}"
INTERNAL_CODE = "000001"
INTERNAL_REASON = "Transferência interna entre unidades"

SOURCES = {
    592: "e5_data",
    596: "e1_emissao",
    590: "e2_emissao",
    595: "f2_emissao",
    589: "f1_emissao",
}


def key(prefix, number, person, series, title=True):
    fields = [
        f"{prefix}_filial",
        f"{prefix}_{number}",
        f"{prefix}_{series}",
        f"{prefix}_{person}",
        f"{prefix}_loja",
    ]
    expressions = [f"nullif(trim({col}),'')" for col in fields]
    expressions[1] = f"doc({expressions[1]})"
    if title:
        expressions += [
            f"nullif(trim({prefix}_tipo),'')",
            f"coalesce(trim({prefix}_parcela),'')",
        ]
    return ",".join(f"{expr} as k{i}" for i, expr in enumerate(expressions))


def route(db, name, title, invoice, e, f, party, counterparty):
    tk = key(e, "num", party, "prefixo")
    ik = key(f, "doc", party, "serie", False)
    mk = key("e5", "numero", counterparty, "prefixo")
    operational = f"countif({OPERATIONAL})" if invoice == 589 else "0"
    catalog = "cad.clientes" if invoice == 595 else "cad.fornecedores"
    code = "a1" if invoice == 595 else "a2"
    db.execute(f"""
    create temp table {name} as
    with notes as (
        select {ik}, count(*) items, min({f}_valbrut) gross, min({f}_doc) invoice_number, {operational} eligible, min({f}_emissao) issued,
          count(distinct {f}_emissao) dates, count(distinct {f}_valbrut) amounts
        from s{invoice} group by all
    ), titles as (
        select {tk},count(*) copies,min({e}_valor) title_value,min({e}_emissao) opened,
               min({e}_vencto) due_date,min({e}_vencrea) actual_due
        from s{title} group by all
    ), movements as (
        select rid,{mk} from m
    )
    select rid,copies,k6='' blank_part,
      k0 is not null and k1 is not null and k2 is not null and
      k3 is not null and k4 is not null and k5 is not null complete,
      case when copies=1 then title_value end title_value,
      case when copies=1 and amounts=1 then gross end gross,
      case when copies=1 then invoice_number end invoice_number,
      case when copies=1 then opened end opened,
      case when copies=1 then due_date end due_date,
      case when copies=1 then actual_due end actual_due,
      case when copies>0 and dates=1 then issued end invoice_date,
      case when copies=1 and dates=1 and amounts<=1 then issued end issued,
      case when copies=1 then items end items,
      case when copies=1 then eligible end eligible,
      case when copies=1 then registered is true end registered,
      case when copies=1 and (dates>1 or amounts>1) then true else false end nf_conflict
    from movements left join titles using(k0,k1,k2,k3,k4,k5,k6)
    left join notes using(k0,k1,k2,k3,k4)
    left join (select distinct {code}_cod k3,{code}_loja k4,true as registered from {catalog}) using(k3,k4)
    """)


def prepare(db):
    db.execute("""
    create macro doc(x) as case when x is not null then
        coalesce(nullif(ltrim(case when regexp_full_match(x,'[0-9]+[.]0+')
        then split_part(x,'.',1) else upper(x) end,'0'),''),'0') end;
    create temp table m as select row_number() over() rid,* from s592
    """)
    route(db, "receber", 596, 595, "e1", "f2", "cliente", "cliente")
    route(db, "pagar", 590, 589, "e2", "f1", "fornece", "clifor")
    db.execute("""
    create temp view audit as
    select m.*,case
       when r.copies>1 or p.copies>1 then 'Título ambíguo'
       when r.copies=1 and p.copies=1 then 'Ambas as rotas'
       when r.copies=1 then 'Somente receber'
       when p.copies=1 then 'Somente pagar'
       when not (r.complete or p.complete) then 'Chave incompleta'
       else 'Sem correspondência' end as classe
    from m join receber r using(rid) join pagar p using(rid)
    """)
    raw = db.sql("select count(*), sum(e5_valor) from m").fetchone()
    if raw != db.sql("select count(*), sum(e5_valor) from audit").fetchone():
        raise ValueError("A reconciliação do 592 falhou")


def policy_views(db):
    db.execute(f"""
    create temp view operational_items as
      select *,case when {OPERATIONAL} then true else false end included
      from s589;
    create temp view financial_review as
      select a.*,r.registered client_found,p.registered supplier_found,
             r.items sales_items,p.items purchase_items,p.eligible,
        case
          when (classe='Somente receber' and e5_cliente='{INTERNAL_CODE}')
            or (classe='Somente pagar' and e5_clifor='{INTERNAL_CODE}') then '{INTERNAL_REASON}'
          when e5_tipodoc in ('ES','E2') then 'Estorno excluído'
          when e5_tipodoc='CP' or e5_motbx='CMP' then 'Compensação no detalhe'
          when e5_tipodoc in ('BA','V2','JR','MT','DC') then 'Sem caixa no extrato'
          when coalesce(e5_tipodoc,'') not in ('VL','BL') then 'Revisar tipo'
          when e5_banco is null and e5_recpag is null then 'Revisar cobertura bancária'
          when nullif(trim(e5_banco),'') is null then 'Sem banco informado'
          when (classe='Somente receber' and e5_recpag is distinct from 'R')
            or (classe='Somente pagar' and e5_recpag is distinct from 'P')
            then 'Revisar direção financeira'
          when e5_valor is null or e5_valor<=0 or e5_data is null then 'Revisar data ou valor'
          when classe='Somente receber' then
            case when r.issued is null then 'Excluído do PMR sem emissão de NF'
                 when r.opened is null then 'Revisar emissão do título'
                 when e5_data<r.opened then 'Receber antecipado'
                 else 'Candidato PMR' end
          when classe='Somente pagar' then
            case when p.items is null or p.nf_conflict then 'Revisar nota de entrada'
                 when p.eligible=0 then 'Fora do PMP operacional'
                 when p.eligible<p.items then 'Mista sem alocação'
                 else 'Candidato PMP' end
          else 'Revisar título'
        end tratamento
      from audit a join receber r using(rid) join pagar p using(rid)
    """)


def tables(db):
    yield (
        "Critérios",
        """
        select tratamento, classe, e5_recpag, nullif(trim(e5_banco),'') is not null tem_banco, e5_tipodoc, e5_motbx, count(*) movimentos,
               sum(e5_valor) valor_registrado
        from financial_review group by all order by movimentos desc""",
    )
    yield (
        "Estornos por origem",
        """
        select e5_tipodoc,classe,count(*) movimentos,countif(client_found) clientes,
        countif(supplier_found) fornecedores,countif(sales_items>0) nf_saida,
        countif(purchase_items>0) nf_entrada
        from financial_review where e5_tipodoc in ('E2','ES','V2')
        group by all order by e5_tipodoc,movimentos desc""",
    )
    yield (
        "Itens de notas mistas",
        """
        with items as (
          select *, bool_or(included) over w and not bool_and(included) over w mixed
          from operational_items
          window w as (partition by f1_filial,f1_serie,doc(f1_doc),f1_fornece,f1_loja)
        )
        select f1_filial,f1_serie,f1_doc,f1_fornece,f1_loja,d1_item,d1_tp,d1_total
        from items where mixed and included
        order by f1_filial,f1_serie,f1_doc,d1_item""",
    )
    yield (
        "Baixas de notas mistas",
        """
        select e5_data,e5_filial,e5_prefixo,e5_numero,e5_parcela,e5_seq,e5_tipodoc,
               e5_motbx,e5_valor valor_registrado,purchase_items,eligible,tratamento
        from financial_review where classe='Somente pagar' and eligible>0
        and eligible<purchase_items order by e5_data""",
    )

    yield (
        "Fontes",
        " union all ".join(
            f"select {r} relatorio,count(*) linhas,min({col}) inicio,max({col}) fim,countif({col} is null) sem_data from s{r}"
            for r, col in SOURCES.items()
        ),
    )
    yield (
        "Rotas",
        " union all ".join(
            f"""
        select '{route}' rota,countif(copies>0 and not blank_part) estrita,
          countif(copies>0 and blank_part) parcela_vazia,
          countif(copies=1) unico,countif(copies>1) ambiguo,
          countif(copies=1 and items is null) sem_nota,
          countif(nf_conflict) conflito_nota,countif(items>1) varios_itens,
          countif(issued is not null) emissao_nf,
          countif(e5_data<issued) antes_nf,countif(e5_data<opened) antes_titulo,
          countif(issued<>opened) emissoes_distintas,
          countif(copies=1 and due_date is null) sem_vencimento,
          countif(copies=1 and actual_due is null) sem_vencimento_real
        from {route} join m using(rid)"""
            for route in ["receber", "pagar"]
        ),
    )
    yield (
        "Origem do título",
        " union all ".join(
            f"""
        select '{route}' rota, count(*) titulo_unico,countif(registered) com_cadastro,
               countif(items>0 and registered) nf_e_cadastro,
               countif(items>0 and not registered) nf_sem_cadastro,
               countif(items is null and registered) cadastro_sem_nf
        from {route} where copies=1"""
            for route in ["receber", "pagar"]
        ),
    )
    yield (
        "PMP operacional",
        """
        select case when items is null then 'Sem nota'
                    when nf_conflict then 'Cabeçalho divergente'
                    when eligible=0 then 'Fora do escopo'
                    when eligible=items then 'Integralmente operacional'
                    else 'Nota mista' end escopo,
               count(*) movimentos, countif(registered) com_fornecedor,
               countif(e5_motbx='CMP') motivo_cmp,
               countif(e5_tipodoc in ('ES','E2')) marcadores_estorno
        from pagar join audit using(rid) where classe='Somente pagar'
        group by all order by movimentos desc""",
    )
    yield (
        "Compensações",
        """
        select classe,e5_tipodoc,e5_tipo,count(*) movimentos,sum(e5_valor) valor_registrado
        from audit where e5_motbx='CMP' group by all order by movimentos desc""",
    )
    yield (
        "Pares candidatos",
        """
        with pares as (
            select e5_data,e5_filial,e5_clifor,e5_loja,e5_valor,
                   countif(e5_tipodoc='CP') cp,countif(e5_tipodoc='BA') ba
            from m where e5_motbx='CMP' and e5_tipodoc in ('BA','CP')
            group by all
        )
        select cp,ba,count(*) grupos from pares group by all order by grupos desc""",
    )
    yield (
        "Ambiguidades",
        """
        select e5_data,e5_filial,e5_prefixo,e5_numero,e5_parcela,e5_tipo,e5_seq,
               e5_tipodoc,e5_motbx,e5_valor valor_registrado,r.copies receber,p.copies pagar,classe
        from audit join receber r using(rid) join pagar p using(rid)
        where classe in ('Título ambíguo','Ambas as rotas') order by e5_data""",
    )
    fields = (
        "e5_filial e5_prefixo e5_numero e5_parcela e5_tipo e5_clifor e5_loja e5_seq"
    )
    keys = ",".join(f"upper(coalesce(trim({k}),''))" for k in fields.split())
    yield (
        "Estornos candidatos",
        f"""
        with groups_ as (
        select countif(e5_tipodoc in ('ES','E2')) marcadores,
               countif(e5_tipodoc='VL') vl,
               countif(e5_tipodoc not in ('VL','ES','E2')) outros
        from m group by {keys} having countif(e5_tipodoc in ('ES','E2'))>0
        )
        select marcadores,vl,outros,count(*) chaves from groups_
        group by all order by chaves desc""",
    )
    for name, groups in [
        ("Vínculos", "classe"),
        ("Combinações", "e5_tipodoc,e5_motbx"),
        ("Detalhamento", "e5_tipodoc,e5_motbx,e5_tipo,classe"),
        ("Mensal", "strftime(e5_data,'%Y-%m') mes,classe"),
    ]:
        yield (
            name,
            f"""select {groups},count(*) movimentos,sum(e5_valor) valor_registrado,
        countif(e5_valor is null) sem_valor,countif(e5_valor=0) zeros,countif(e5_valor<0) negativos,
        countif(e5_vldesco<>0) com_desconto,countif(e5_data is null) sem_data
        from audit group by all order by movimentos desc""",
        )


def export(db, path):
    with xlsxwriter.Workbook(
        str(path), {"strings_to_formulas": False, "strings_to_urls": False}
    ) as book:
        header = book.add_format(
            {"bold": True, "bg_color": "#102A49", "font_color": "#74EEDD"}
        )
        day = book.add_format({"num_format": "dd/mm/yyyy"})
        money = book.add_format({"num_format": "#,##0.00########"})
        intro = book.add_worksheet("Leitura")
        intro.set_column(0, 0, 116)
        intro.write(0, 0, "Nexus | Auditoria financeira da Silver", header)
        for i, line in enumerate(
            [
                "O valor registrado é a soma bruta do 592. Não representa entrada ou saída líquida.",
                "Rotas distingue parcelas explícitas e parcelas únicas, vazias nos dois lados.",
                "VL e BL exigem banco e direção compatível com a origem do título (R para PMR e P para PMP).",
                "O PMP operacional classifica itens PA, ME, MP, EM, PP e SI antes de avaliar a baixa. Várias linhas de nota podem representar itens.",
                "Vínculos separa os movimentos em grupos exclusivos. Nenhum movimento foi removido.",
                "Ambiguidades lista casos para análise interna. Não distribuir a planilha fora da equipe autorizada.",
                "Estornos candidatos agrupa chaves com ES ou E2. A contagem de VL e outros não comprova cancelamento.",
                "Pares candidatos agrupa CMP por data, filial, contraparte, loja e valor. Coincidência não comprova pareamento.",
                "Aba PMP operacional inclui candidatos antes de estornos, compensações e regras de caixa.",
                "Critérios preserva CP e motivo CMP apenas no detalhe de PMR e PMP. ES e E2 ficam fora dos indicadores.",
                "Itens de notas mistas lista só itens operacionais do 589, sem multiplicar por baixas nem ratear.",
                "Baixas de notas mistas traz o valor do movimento completo. Não somar como custo operacional.",
                "Mensal usa a data do movimento. Os prazos médios dependem da validação das regras de caixa.",
            ],
            1,
        ):
            intro.write(i, 0, line)
        for title, query in tables(db):
            tab = book.add_worksheet(title)
            result = db.execute(query)
            names = [f[0] for f in result.description]
            rows = result.fetchall()
            tab.write_row(0, 0, names, header)
            tab.freeze_panes(1, 1)
            for col, n in enumerate(names):
                tab.set_column(col, col, max(21, len(n) + 4))
            for i, row in enumerate(rows, 1):
                for j, value in enumerate(row):
                    field = names[j]
                    style = (
                        day
                        if field in ("inicio", "fim", "e5_data")
                        else money
                        if field in ("valor_registrado", "d1_total")
                        else None
                    )
                    tab.write(i, j, "(vazio)" if value == "" else value, style)
            tab.autofilter(0, 0, len(rows), len(names) - 1)
            if title in ("Origem do título", "PMP operacional"):
                print(names, rows)
            elif title == "Vínculos":
                print([(row[0], row[1]) for row in rows])
            else:
                print(title, len(rows))


def inventory():
    return {
        p: (p.stat().st_size, p.stat().st_mtime_ns)
        for r in SOURCES
        for p in Path("/silver", str(r)).glob("*.parquet")
    }


if __name__ == "__main__":
    files = inventory()
    with duckdb.connect(
        config={"threads": 1, "memory_limit": "850MB", "temp_directory": "/tmp/finance"}
    ) as db:
        for r in SOURCES:
            db.execute(
                f"create view s{r} as select * from read_parquet('/silver/{r}/*.parquet')"
            )
        db.execute("attach '/silver/nexus.duckdb' as cad (read_only)")
        prepare(db)
        policy_views(db)
        dest = Path("/out/financeiro.xlsx")
        temp = dest.with_suffix(".partial")
        from relationships import PATHS, measure

        for spec, table in zip(PATHS[:2], ("receber", "pagar"), strict=True):
            graph = measure(db, *spec)
            counts = db.sql(
                f"select count(*),count(copies),countif(copies>1) from {table}"
            ).fetchone()
            if counts != (graph["total"], graph["matched"], graph["multiple"]):
                raise ValueError("Divergência entre grafo e auditoria")
        export(db, temp)
        if inventory() != files:
            temp.unlink()
            raise RuntimeError("A Silver mudou durante a auditoria. Repita a execução.")
        temp.replace(dest)
