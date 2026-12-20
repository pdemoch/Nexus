"""Read-only finance profiling. No eligibility or allocation is inferred."""

from pathlib import Path

import duckdb
import xlsxwriter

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
    operational = (
        "countif(d1_tp in ('PA','ME','MP','EM','PP'))" if invoice == 589 else "0"
    )
    catalog = "cad.clientes" if invoice == 595 else "cad.fornecedores"
    code = "a1" if invoice == 595 else "a2"
    db.execute(f"""
    create temp table {name} as
    with notes as (
        select {ik}, count(*) items, {operational} eligible, min({f}_emissao) issued,
          count(distinct {f}_emissao) dates, count(distinct {f}_valbrut) amounts
        from s{invoice} group by all
    ), titles as (
        select {tk},count(*) copies,min({e}_emissao) opened,
               min({e}_vencto) due_date,min({e}_vencrea) actual_due
        from s{title} group by all
    ), movements as (
        select rid,{mk} from m
    )
    select rid,copies,k6='' blank_part,
      k0 is not null and k1 is not null and k2 is not null and
      k3 is not null and k4 is not null and k5 is not null complete,
      case when copies=1 then opened end opened,
      case when copies=1 then due_date end due_date,
      case when copies=1 then actual_due end actual_due,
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


def tables(db):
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
                "O PMP operacional classifica itens PA, ME, MP, EM e PP antes de avaliar a baixa. Várias linhas de nota podem representar itens.",
                "Vínculos separa os movimentos em grupos exclusivos. Nenhum movimento foi removido.",
                "Ambiguidades lista casos para análise interna. Não distribuir a planilha fora da equipe autorizada.",
                "Estornos candidatos agrupa chaves com ES ou E2. A contagem de VL e outros não comprova cancelamento.",
                "Pares candidatos agrupa CMP por data, filial, contraparte, loja e valor. Coincidência não comprova pareamento.",
                "Aba PMP operacional inclui candidatos antes de estornos, compensações e regras de caixa.",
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
                        if field == "valor_registrado"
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
