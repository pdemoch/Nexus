"""Render a Portuguese dictionary from local schema profiles."""

import json
import sys
from pathlib import Path

from catalog import REPORTS

GRAIN = {
    150: "Pedido, produto e situação. Um ID pode aparecer em vários status.",
    152: "Cadastro de produtos. Verificar códigos repetidos antes da junção.",
    188: "Hierarquia comercial atual do cliente por loja.",
    589: "Item de nota de entrada. F1 é cabeçalho e D1 é item.",
    590: "Título a pagar. Prefixo e parcela podem estar em branco.",
    591: "Componente da estrutura de produto na captura diária.",
    592: "Movimento bancário. Identificar o tipo da contraparte antes de associar.",
    595: "Item de nota de saída. F2 é cabeçalho e D2 é item.",
    596: "Título a receber. Confirmar tratamento da parcela ausente.",
    611: "Cliente e loja no cadastro atual.",
    614: "Fornecedor e loja no cadastro atual.",
    617: "Movimento de estoque. Validar sinais e estornos.",
    619: "Saldo de fechamento. Não somar saldos de datas diferentes.",
    624: "Posição de estoque por lote no dia da captura.",
    625: "Custo de estoque no dia da captura. Não somar custos unitários.",
    629: "Linha de venda do site. Conciliar com o 150 antes de consolidar receitas.",
    630: "Meta de venda mensal. Granularidade comercial pendente de validação.",
}

GLOSSARY = """filial Filial
filialestfatu Filial de estoque ou faturamento
id Identificador na origem
cfop Código fiscal da operação
pedido_cliente Pedido do cliente
dtapedido Data do pedido
dtaentrega Data de entrega
razaosocial Razão social
descricao Descrição
qtpedido Quantidade pedida
qtfatura Quantidade faturada
qtcd Quantidade CD
qtpendencia Quantidade pendente
qtcorte Quantidade cortada
qtestoque Quantidade em estoque
vlpedido Valor pedido
vlcorte Valor cortado
vlfatura Valor faturado
vlcd Valor CD
vlpendencia Valor pendente
cod_motivo_corte Código do motivo de corte
desc_motivo_corte Descrição do motivo de corte
status Situação informada
export_id Identificador de exportação
rowid_oracle Referência técnica Oracle
cod Código
cgc Documento fiscal
tipo_pessoa Tipo de pessoa
leadtm Prazo de atendimento
dde DDE a confirmar
codigo_pagamento Código de pagamento
descricao_pagamento Descrição do pagamento
doc Documento
serie Série
emissao Data de emissão
fornece Fornecedor
valbrut Total bruto do documento
dtdigit Data de digitação
dupl Duplicata
tpcompl Tipo de complemento
quant Quantidade
vunit Valor unitário
total Total do item
tp Tipo de item
lotectl Controle de lote
sdoc Série documental
numlote Número do lote
dtvalid Data de validade
tes Tipo de entrada ou saída
lotefor Lote do fornecedor
xdescri Descrição do item
um Unidade de medida
cc Centro de custo
num Número do título
vencto Vencimento
vencrea Vencimento real
trt Tratamento a confirmar
comp Produto componente
clifor Contraparte
motbx Motivo de baixa
vldesco Desconto
seq Sequência
tipodoc Tipo de documento
tm Tipo de movimento
op Ordem de produção
cf Código fiscal a confirmar
qini Quantidade inicial
qtdori Quantidade original
origlan Origem do lançamento
qemppre Quantidade pré-empenhada
qaclass Quantidade a classificar
prclot Preço do lote
dfabric Data de fabricação
qtd Quantidade
region Região
codven Código de vendedor
descve Descrição do vendedor
comerc Classificação comercial a confirmar
codprd Produto
dscprd Descrição do produto
metacx Meta em caixas
metars Meta em reais
razao Razão social"""
LABEL = dict(line.split(" ", 1) for line in GLOSSARY.splitlines())
LABEL.update(
    {
        "e5_banco": "Código do banco",
        "e5_recpag": "Direção financeira (R recebe, P paga)",
        "zmt_cnpj": "CNPJ da meta",
        "n fantasia": "Nome fantasia",
        "cod grp emp": "Código do grupo empresarial",
        "grp empresa": "Grupo empresarial",
        "razao social": "Razão social",
        "Codigo": "Código do produto",
        "Descricao": "Descrição",
        "Cod. Grupo": "Código do grupo",
        "g1_cod": "Produto pai",
        "a1_cod": "Cliente",
        "a2_cod": "Fornecedor",
        **{k + "_cod": "Produto" for k in ("d1", "d2", "d3", "b9", "b2")},
    }
)
DATES = [
    "dtapedido",
    "dtaentrega",
    "emissao",
    "dtdigit",
    "dtvalid",
    "vencto",
    "vencrea",
    "data",
    "dfabric",
    "data_emissao",
]
NUMERIC = [
    "Peso",
    "leadtm",
    "quant",
    "vunit",
    "total",
    "valbrut",
    "valor",
    "perda",
    "vldesco",
    "qini",
    "qtdori",
    "saldo",
    "empenho",
    "qemppre",
    "qaclass",
    "prclot",
    "qtd",
    "metacx",
    "metars",
]


def describe(k):
    short = (
        k.split("_", 1)[1]
        if k.split("_")[0]
        in [
            "f1",
            "f2",
            "d1",
            "d2",
            "d3",
            "e1",
            "e2",
            "e5",
            "a1",
            "a2",
            "g1",
            "b2",
            "b8",
            "b9",
            "zmt",
            "c6",
        ]
        else k
    )
    label = LABEL.get(k, LABEL.get(short, short.replace("_", " ").capitalize()))
    kind = "TEXT"
    if short in DATES:
        kind = "DATE"
    if short in NUMERIC or short.startswith(("qt", "vl", "vini", "cm", "custo")):
        kind = "DECIMAL"
    for prefix, meaning in [
        ("vini", "Valor inicial"),
        ("cm", "Custo médio"),
        ("custo", "Custo"),
    ]:
        if short.startswith(prefix) and short[-1].isdigit():
            label = meaning + " " + short[-1]
    if k in {
        "a1_cgc",
        "a2_cgc",
        "cgc",
        "a1_nome",
        "a2_nome",
        "razaosocial",
        "razao social",
        "n fantasia",
        "vendedor_nome",
        "gerente_nome",
        "supervisor_nome",
        "zmt_descve",
        "zmt_cnpj",
        "rowid_oracle",
    }:
        label += " · acesso restrito sugerido"
    label = (
        label.replace("Supervisor", "Coordenador")
        .replace("Vendedor", "Executivo")
        .replace("vendedor", "executivo")
    )
    return label, kind


def number(v):
    return f"{v:,}".replace(",", ".")


def render(folder):
    data = {
        r: json.loads((folder / f"{r}.json").read_text(encoding="utf8"))
        for r in sorted(REPORTS)
    }
    lines = [
        "# Dicionário de dados do Nexus",
        "",
        f"{len(data)} relatórios, {sum(len(p['fields']) for p in data.values())} campos e {number(sum(p['rows'] for p in data.values()))} registros examinados.",
        "",
        "Tipos e descrições são propostas de interpretação. Códigos continuam textuais para preservar zeros iniciais. Confirmar unidade, escala e significado com a área responsável. A coluna de vazios inclui nulos e texto sem conteúdo após remover espaços externos. Os nomes de campo vieram da primeira linha da partição mais recente com dados de cada relatório. A contagem usa todas as partições com linhas disponíveis na leitura de cada fonte.",
        "",
        "## Chaves candidatas",
        "",
        "Incompletas são linhas sem algum componente preenchido. Excedentes contam ocorrências além da primeira somente nas chaves completas. _period representa a data de captura nos snapshots diários. Unicidade observada não estabelece uma chave de negócio estável.",
        "",
        "| Fonte | Campos | Incompletas | Excedentes |",
        "|---|---|---:|---:|",
    ]
    for r, p in data.items():
        for key in p["keys"]:
            lines.append(
                f"| {r} | {key['fields'].replace(' ', ' + ')} | {number(key['missing'])} | {number(key['excess'])} |"
            )
    lines.extend(
        [
            "",
            "## Relacionamentos",
            "",
            "Contagem por linha de origem com chave completa após remover espaços externos. Uma linha ambígua encontra mais de um registro no destino. Validar vigência antes de usar cadastros atuais em competências históricas.",
            "",
            "| Origem | Destino | Elegíveis | Sem cadastro | Ambíguas |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for r, p in data.items():
        for link in p["links"]:
            t = link["target"]
            lines.append(
                f"| {r} · {link['fields']} | {t} · {data[t]['keys'][0]['fields']} | {number(link['eligible'])} | {number(link['eligible'] - link['hits'])} | {number(link['ambiguous'])} |"
            )
    for r, p in data.items():
        name, k = REPORTS[r]
        mode = {
            "current": "última versão",
            "day": "dia",
            "daily": "última captura de cada dia",
            "closing": "último dia do mês",
            "month": "primeiro dia do mês",
        }[k]
        lines.extend(
            [
                "",
                f"## {r} · {name}",
                "",
                f"{GRAIN[r]} Partição por {mode}. {number(p['rows'])} linhas.",
                "",
                "| Campo | Interpretação | Tipo proposto | Vazios |",
                "|---|---|---|---:|",
            ]
        )
        for field, meta in p["fields"].items():
            desc, kind = describe(field)
            lines.append(f"| `{field}` | {desc} | {kind} | {number(meta['blank'])} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    Path(sys.argv[2]).write_text(
        render(Path(sys.argv[1])), encoding="utf8", newline="\n"
    )
