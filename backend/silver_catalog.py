"""Publish a local DuckDB catalog without rewriting historical sales."""

from pathlib import Path

import duckdb
from db import tx

FILE = Path("/silver/nexus.duckdb")
VERSION = "sales-v3"
COLUMNS = {
    152: "Codigo|Descricao|Tipo|Unidade|Cod. Grupo|Grupo|Fabricante|Categoria|Foco|Peso|Bloqueado",
    611: "a1_filial|a1_cod|a1_loja|a1_nome|a1_cgc|segmento|regional",
    188: "export_id|rowid_oracle|bloqueado|id|cod|loja|cgc|tipo_pessoa|razao social|n fantasia|estado|municipio|segmento|canal|regional|modalidade|cod grp emp|grp empresa|leadtm|fracionamento lote|dde|vendedor_cod|vendedor_nome|gerente_cod|gerente_nome|supervisor_cod|supervisor_nome|codigo_pagamento|descricao_pagamento",
    614: "a2_cod|a2_loja|a2_nome|a2_cgc",
}
TABLES = {152: "produtos", 611: "clientes", 188: "hierarquia", 614: "fornecedores"}
KEYS = {152: "Codigo", 611: "a1_cod,a1_loja", 188: "cod,loja", 614: "a2_cod,a2_loja"}
HIERARCHY_SQL = """CREATE VIEW hierarquia_comercial AS
SELECT * EXCLUDE (sem_supervisor, gerente_cod, gerente_nome, supervisor_cod, supervisor_nome, vendedor_cod, vendedor_nome),
    nullif(gerente_cod,'') AS gerente_cod, nullif(gerente_nome,'') AS gerente_nome,
    CASE WHEN sem_supervisor THEN nullif(gerente_cod,'') ELSE nullif(supervisor_cod,'') END AS coordenador_cod,
    CASE WHEN sem_supervisor THEN nullif(gerente_nome,'') ELSE nullif(supervisor_nome,'') END AS coordenador_nome,
    nullif(vendedor_cod,'') AS executivo_cod, nullif(vendedor_nome,'') AS executivo_nome,
    sem_supervisor AND (nullif(gerente_cod,'') IS NOT NULL OR nullif(gerente_nome,'') IS NOT NULL)
        AS coordenador_assumido_pelo_gerente
FROM (SELECT *, nullif(supervisor_cod,'') IS NULL AND nullif(supervisor_nome,'') IS NULL
    AS sem_supervisor FROM hierarquia)"""
SALES_SQL = """CREATE VIEW vendas_150 AS
SELECT
    v.filial,v.filialestfatu,v.id,v.origem,v.operacao,v.cfop,v.pedido,v.pedido_cliente,
    v.dtapedido,v.dtaentrega,v.local,v.cod_motivo_corte,v.desc_motivo_corte,
    v.status,v.referencia,v.cliente,v.loja,v.produto,
    v.qtpedido,v.qtfatura,v.qtcd,v.qtpendencia,v.qtcorte,v.qtestoque,
    v.vlpedido,v.vlcorte,v.vlfatura,v.vlcd,v.vlpendencia,
    coalesce(v.operacao='51',false) AS bonificacao,
    CASE upper(h.regional) WHEN 'EIC' THEN 'Doações'
        WHEN 'FIFEIRO' THEN 'Próximo ao vencimento' END AS canal_especial,
    c.a1_nome AS razaosocial,c.a1_cgc AS cgc,c.segmento,c.a1_filial AS filial_cliente,
    h."n fantasia" AS nome_fantasia,h.tipo_pessoa,h.bloqueado AS cliente_bloqueado,
    h.regional,h.canal,h.modalidade,h.estado AS uf,h.municipio,
    h."cod grp emp" AS grupo_empresa_cod,h."grp empresa" AS grupo_empresa,
    h.leadtm,h."fracionamento lote" AS fracionamento_lote,h.dde,
    h.codigo_pagamento,h.descricao_pagamento,
    h.gerente_cod,h.gerente_nome,h.coordenador_cod,h.coordenador_nome,
    h.executivo_cod,h.executivo_nome,h.coordenador_assumido_pelo_gerente,
    p.Descricao AS descricao,p.Tipo AS tipo_produto,p.Unidade AS unidade,
    p."Cod. Grupo" AS grupo_produto_cod,p.Grupo AS grupo_produto,
    p.Fabricante,p.Categoria,p.Foco,p.Peso,p.Bloqueado AS produto_bloqueado,
    c.a1_nome AS nome_cliente_atual,c.segmento AS segmento_cliente_atual,
    c.regional AS regional_cliente_atual,h.regional AS regional_hierarquia_atual,
    h.canal AS canal_hierarquia_atual,
    p.Descricao AS descricao_produto_atual,p.Tipo AS tipo_produto_atual,
    p.Unidade AS unidade_atual,p.Grupo AS grupo_atual,p.Categoria AS categoria_atual,
    p.Fabricante AS fabricante_atual,p.Bloqueado AS produto_bloqueado_atual,
    c.a1_cod IS NOT NULL AS cliente_encontrado,
    h.cod IS NOT NULL AS hierarquia_encontrada,
    p.Codigo IS NOT NULL AS produto_encontrado
FROM read_parquet('/silver/150/*.parquet') v
LEFT JOIN clientes c ON nullif(v.cliente,'')=c.a1_cod AND nullif(v.loja,'')=c.a1_loja
LEFT JOIN hierarquia_comercial h ON nullif(v.cliente,'')=h.cod AND nullif(v.loja,'')=h.loja
LEFT JOIN produtos p ON nullif(v.produto,'')=p.Codigo"""


def sources():
    with tx() as c:
        c.execute("SET TRANSACTION READ ONLY")
        c.execute("""SELECT report,path,sha256,rows_count FROM partitions
        WHERE period='current' AND report IN (152,611,188,614) ORDER BY report""")
        return {r["report"]: r for r in c}


def dimension(db, report, path, expected):
    names = COLUMNS[report].split("|")
    cols = {k: "VARCHAR" for k in names}
    fields = ",".join(f'trim("{k}") as "{k}"' for k in names)
    table = TABLES[report]
    db.execute(
        f"""create or replace temp table incoming as select {fields},ordinality as posicao_origem
      from read_json(?,format='array',columns={cols}) with ordinality""",
        [str(path)],
    )
    if db.execute("select count(*) from incoming").fetchone()[0] != expected:
        raise ValueError("snapshot_count")
    if report == 152:
        db.execute("""create table produtos as select * from incoming
        qualify row_number() over(partition by Codigo order by posicao_origem desc)=1""")
    else:
        db.execute(f"create table {table} as select * from incoming")
    duplicates = db.execute(
        f"select count(*) from (select 1 from {table} group by {KEYS[report]} having count(*)>1)"
    ).fetchone()[0]
    if duplicates:
        raise ValueError(f"duplicate_key_{report}")
    db.execute("drop table incoming")


def refresh():
    src = sources()
    if src.keys() != COLUMNS.keys() or not all(p["sha256"] for p in src.values()):
        raise ValueError("missing_source")
    token = VERSION + "-" + "-".join(p["sha256"] for p in src.values())
    if FILE.exists():
        with duckdb.connect(str(FILE), read_only=True) as current:
            if current.execute("select token from versao").fetchone()[0] == token:
                return False
    tmp = FILE.with_suffix(".partial")
    tmp.unlink(missing_ok=True)
    Path(str(tmp) + ".wal").unlink(missing_ok=True)
    try:
        with duckdb.connect(
            str(tmp), config={"threads": 1, "memory_limit": "150MB"}
        ) as db:
            for report, p in src.items():
                dimension(db, report, Path("/bronze") / p["path"], p["rows_count"])
            db.execute(HIERARCHY_SQL)
            db.execute(SALES_SQL)
            db.execute("create table versao as select ? as token", [token])
        if sources() != src:
            raise ValueError("source_changed")
        tmp.replace(FILE)
        return True
    finally:
        tmp.unlink(missing_ok=True)
