# Dicionário de dados do Nexus

17 relatórios, 270 campos e 12.179.386 registros examinados.

Tipos e descrições são propostas de interpretação. Códigos continuam textuais para preservar zeros iniciais. Confirmar unidade, escala e significado com a área responsável. A coluna de vazios inclui nulos e texto sem conteúdo após remover espaços externos. Os nomes de campo vieram da primeira linha da partição mais recente com dados de cada relatório. A contagem usa todas as partições com linhas disponíveis na leitura de cada fonte.

## Chaves candidatas

Incompletas são linhas sem algum componente preenchido. Excedentes contam ocorrências além da primeira somente nas chaves completas. _period representa a data de captura nos snapshots diários. Unicidade observada não estabelece uma chave de negócio estável.

| Fonte | Campos | Incompletas | Excedentes |
|---|---|---:|---:|
| 150 | id | 0 | 33 |
| 150 | id + status | 0 | 0 |
| 152 | Codigo | 0 | 11 |
| 188 | cod + loja | 0 | 0 |
| 188 | id | 0 | 0 |
| 589 | f1_filial + f1_doc + f1_serie + f1_fornece + f1_loja + d1_item | 58 | 41 |
| 590 | e2_filial + e2_prefixo + e2_num + e2_parcela + e2_tipo + e2_fornece + e2_loja | 203.245 | 0 |
| 591 | _period + g1_filial + g1_cod + g1_comp + g1_trt | 6.869 | 0 |
| 591 | _period + g1_filial + g1_cod + g1_comp | 0 | 0 |
| 592 | e5_filial + e5_prefixo + e5_numero + e5_parcela + e5_tipo + e5_clifor + e5_loja + e5_data + e5_seq + e5_tipodoc | 482.766 | 6 |
| 595 | f2_filial + f2_doc + f2_serie + f2_cliente + f2_loja + d2_item | 0 | 336 |
| 596 | e1_filial + e1_prefixo + e1_num + e1_parcela + e1_tipo + e1_cliente + e1_loja | 134.767 | 0 |
| 611 | a1_cod + a1_loja | 0 | 0 |
| 614 | a2_cod + a2_loja | 0 | 0 |
| 617 | d3_filial + d3_emissao + d3_doc + d3_tm + d3_cod + d3_local + d3_lotectl + d3_op | 587.065 | 146.402 |
| 619 | b9_filial + b9_cod + b9_local + b9_data | 35.430 | 5 |
| 624 | _period + b8_filial + b8_produto + b8_local + b8_lotectl + b8_numlote | 2.557 | 0 |
| 624 | _period + b8_filial + b8_chave | 2.557 | 0 |
| 624 | _period + b8_filial + b8_produto + b8_local + b8_lotectl | 2 | 0 |
| 625 | _period + b2_filial + b2_cod + b2_local | 4 | 0 |
| 629 | filial + pedido + produto + c6_local | 0 | 6.326 |
| 630 | zmt_filial + zmt_ano + zmt_mes + zmt_region + zmt_codven + zmt_codprd | 6 | 869.704 |

## Relacionamentos

Contagem por linha de origem com chave completa após remover espaços externos. Uma linha ambígua encontra mais de um registro no destino. Validar vigência antes de usar cadastros atuais em competências históricas.

| Origem | Destino | Elegíveis | Sem cadastro | Ambíguas |
|---|---|---:|---:|---:|
| 150 · produto | 152 · Codigo | 653.256 | 0 | 0 |
| 150 · cliente loja | 611 · a1_cod a1_loja | 653.256 | 0 | 0 |
| 150 · cliente loja | 188 · cod loja | 653.256 | 0 | 0 |
| 188 · cod loja | 611 · a1_cod a1_loja | 54.475 | 0 | 0 |
| 589 · d1_cod | 152 · Codigo | 950.602 | 5 | 918 |
| 589 · f1_fornece f1_loja | 614 · a2_cod a2_loja | 950.602 | 37.615 | 0 |
| 590 · e2_fornece e2_loja | 614 · a2_cod a2_loja | 267.902 | 0 | 0 |
| 591 · g1_cod | 152 · Codigo | 6.883 | 4 | 0 |
| 591 · g1_comp | 152 · Codigo | 6.883 | 0 | 82 |
| 592 · e5_clifor e5_loja | 611 · a1_cod a1_loja | 591.696 | 176.728 | 0 |
| 592 · e5_clifor e5_loja | 614 · a2_cod a2_loja | 591.696 | 265.564 | 0 |
| 595 · d2_cod | 152 · Codigo | 1.411.794 | 0 | 501 |
| 595 · f2_cliente f2_loja | 611 · a1_cod a1_loja | 1.411.794 | 10.442 | 0 |
| 596 · e1_cliente e1_loja | 611 · a1_cod a1_loja | 209.103 | 1 | 0 |
| 617 · d3_cod | 152 · Codigo | 1.098.539 | 0 | 9.037 |
| 619 · b9_cod | 152 · Codigo | 5.437.107 | 12.482 | 5.914 |
| 624 · b8_produto | 152 · Codigo | 2.557 | 0 | 19 |
| 625 · b2_cod | 152 · Codigo | 29.879 | 43 | 82 |
| 629 · produto | 152 · Codigo | 174.311 | 0 | 0 |
| 630 · zmt_codprd | 152 · Codigo | 1.158.460 | 39 | 0 |

## 150 · Pedidos e vendas

Pedido, produto e situação. Um ID pode aparecer em vários status. Partição por dia. 653.256 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `filial` | Filial | TEXT | 0 |
| `filialestfatu` | Filial de estoque ou faturamento | TEXT | 1 |
| `id` | Identificador na origem | TEXT | 0 |
| `origem` | Origem | TEXT | 0 |
| `operacao` | Operacao | TEXT | 0 |
| `cfop` | Código fiscal da operação | TEXT | 653.255 |
| `pedido` | Pedido | TEXT | 0 |
| `pedido_cliente` | Pedido do cliente | TEXT | 1 |
| `dtapedido` | Data do pedido | DATE | 0 |
| `dtaentrega` | Data de entrega | DATE | 6 |
| `vendedor` | Executivo | TEXT | 0 |
| `modalidade` | Modalidade | TEXT | 20 |
| `canal` | Canal | TEXT | 4.881 |
| `regional` | Regional | TEXT | 1 |
| `cliente` | Cliente | TEXT | 0 |
| `razaosocial` | Razão social · acesso restrito sugerido | TEXT | 0 |
| `loja` | Loja | TEXT | 0 |
| `uf` | Uf | TEXT | 0 |
| `municipio` | Municipio | TEXT | 0 |
| `local` | Local | TEXT | 0 |
| `produto` | Produto | TEXT | 0 |
| `descricao` | Descrição | TEXT | 0 |
| `qtpedido` | Quantidade pedida | DECIMAL | 0 |
| `qtfatura` | Quantidade faturada | DECIMAL | 0 |
| `qtcd` | Quantidade CD | DECIMAL | 0 |
| `qtpendencia` | Quantidade pendente | DECIMAL | 0 |
| `qtcorte` | Quantidade cortada | DECIMAL | 0 |
| `qtestoque` | Quantidade em estoque | DECIMAL | 0 |
| `vlpedido` | Valor pedido | DECIMAL | 0 |
| `vlcorte` | Valor cortado | DECIMAL | 0 |
| `vlfatura` | Valor faturado | DECIMAL | 0 |
| `vlcd` | Valor CD | DECIMAL | 0 |
| `vlpendencia` | Valor pendente | DECIMAL | 0 |
| `cod_motivo_corte` | Código do motivo de corte | TEXT | 562.260 |
| `desc_motivo_corte` | Descrição do motivo de corte | TEXT | 562.260 |
| `status` | Situação informada | TEXT | 0 |

## 152 · Produtos

Cadastro de produtos. Verificar códigos repetidos antes da junção. Partição por última versão. 13.872 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `Codigo` | Código do produto | TEXT | 0 |
| `Descricao` | Descrição | TEXT | 0 |
| `Tipo` | Tipo | TEXT | 0 |
| `Unidade` | Unidade | TEXT | 0 |
| `Cod. Grupo` | Código do grupo | TEXT | 0 |
| `Grupo` | Grupo | TEXT | 12.977 |
| `Fabricante` | Fabricante | TEXT | 12.560 |
| `Categoria` | Categoria | TEXT | 12.993 |
| `Foco` | Foco | TEXT | 13.319 |
| `Peso` | Peso | DECIMAL | 0 |
| `Bloqueado` | Bloqueado | TEXT | 0 |

## 188 · Hierarquia de clientes

Hierarquia comercial atual do cliente por loja. Partição por última versão. 54.475 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `export_id` | Identificador de exportação | TEXT | 0 |
| `rowid_oracle` | Referência técnica Oracle · acesso restrito sugerido | TEXT | 0 |
| `bloqueado` | Bloqueado | TEXT | 0 |
| `id` | Identificador na origem | TEXT | 0 |
| `cod` | Código | TEXT | 0 |
| `loja` | Loja | TEXT | 0 |
| `cgc` | Documento fiscal · acesso restrito sugerido | TEXT | 24 |
| `tipo_pessoa` | Tipo de pessoa | TEXT | 8 |
| `razao social` | Razão social · acesso restrito sugerido | TEXT | 0 |
| `n fantasia` | Nome fantasia · acesso restrito sugerido | TEXT | 0 |
| `estado` | Estado | TEXT | 37 |
| `municipio` | Municipio | TEXT | 37 |
| `segmento` | Segmento | TEXT | 0 |
| `canal` | Canal | TEXT | 0 |
| `regional` | Regional | TEXT | 0 |
| `modalidade` | Modalidade | TEXT | 0 |
| `cod grp emp` | Código do grupo empresarial | TEXT | 4.823 |
| `grp empresa` | Grupo empresarial | TEXT | 0 |
| `leadtm` | Prazo de atendimento | DECIMAL | 0 |
| `fracionamento lote` | Fracionamento lote | TEXT | 37 |
| `dde` | DDE a confirmar | TEXT | 0 |
| `vendedor_cod` | Executivo cod | TEXT | 10 |
| `vendedor_nome` | Executivo nome · acesso restrito sugerido | TEXT | 10 |
| `gerente_cod` | Gerente cod | TEXT | 23 |
| `gerente_nome` | Gerente nome · acesso restrito sugerido | TEXT | 23 |
| `supervisor_cod` | Coordenador cod | TEXT | 52.231 |
| `supervisor_nome` | Coordenador nome · acesso restrito sugerido | TEXT | 52.231 |
| `codigo_pagamento` | Código de pagamento | TEXT | 122 |
| `descricao_pagamento` | Descrição do pagamento | TEXT | 122 |

## 589 · Notas de entrada

Item de nota de entrada. F1 é cabeçalho e D1 é item. Partição por dia. 950.602 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `f1_filial` | Filial | TEXT | 0 |
| `f1_doc` | Documento | TEXT | 0 |
| `f1_serie` | Série | TEXT | 58 |
| `f1_emissao` | Data de emissão | DATE | 0 |
| `f1_fornece` | Fornecedor | TEXT | 0 |
| `f1_loja` | Loja | TEXT | 0 |
| `f1_valbrut` | Total bruto do documento | DECIMAL | 0 |
| `f1_tipo` | Tipo | TEXT | 0 |
| `f1_dtdigit` | Data de digitação | DATE | 0 |
| `f1_dupl` | Duplicata | TEXT | 681.887 |
| `f1_tpcompl` | Tipo de complemento | TEXT | 940.812 |
| `d1_cod` | Produto | TEXT | 0 |
| `d1_quant` | Quantidade | DECIMAL | 0 |
| `d1_vunit` | Valor unitário | DECIMAL | 0 |
| `d1_total` | Total do item | DECIMAL | 0 |
| `d1_tp` | Tipo de item | TEXT | 0 |
| `d1_lotectl` | Controle de lote | TEXT | 219.032 |
| `d1_doc` | Documento | TEXT | 0 |
| `d1_sdoc` | Série documental | TEXT | 58 |
| `d1_fornece` | Fornecedor | TEXT | 0 |
| `d1_loja` | Loja | TEXT | 0 |
| `d1_numlote` | Número do lote | TEXT | 950.551 |
| `d1_dtvalid` | Data de validade | DATE | 205.264 |
| `d1_tes` | Tipo de entrada ou saída | TEXT | 168 |
| `d1_lotefor` | Lote do fornecedor | TEXT | 931.027 |
| `d1_item` | Item | TEXT | 0 |
| `d1_xdescri` | Descrição do item | TEXT | 9.802 |
| `d1_um` | Unidade de medida | TEXT | 0 |
| `d1_cc` | Centro de custo | TEXT | 60 |
| `d1_grupo` | Grupo | TEXT | 0 |

## 590 · Contas a pagar

Título a pagar. Prefixo e parcela podem estar em branco. Partição por dia. 267.902 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `e2_filial` | Filial | TEXT | 0 |
| `e2_prefixo` | Prefixo | TEXT | 487 |
| `e2_num` | Número do título | TEXT | 0 |
| `e2_parcela` | Parcela | TEXT | 203.171 |
| `e2_tipo` | Tipo | TEXT | 0 |
| `e2_fornece` | Fornecedor | TEXT | 0 |
| `e2_loja` | Loja | TEXT | 0 |
| `e2_valor` | Valor | DECIMAL | 0 |
| `e2_emissao` | Data de emissão | DATE | 0 |
| `e2_vencto` | Vencimento | DATE | 0 |
| `e2_vencrea` | Vencimento real | DATE | 0 |

## 591 · Estrutura de produtos

Componente da estrutura de produto na captura diária. Partição por última captura de cada dia. 6.883 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `g1_filial` | Filial | TEXT | 0 |
| `g1_cod` | Produto pai | TEXT | 0 |
| `g1_trt` | Tratamento a confirmar | TEXT | 6.869 |
| `g1_comp` | Produto componente | TEXT | 0 |
| `g1_quant` | Quantidade | DECIMAL | 0 |
| `g1_perda` | Perda | DECIMAL | 0 |

## 592 · Movimentação bancária

Movimento bancário. Identificar o tipo da contraparte antes de associar. Partição por dia. 647.956 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `e5_filial` | Filial | TEXT | 0 |
| `e5_prefixo` | Prefixo | TEXT | 57.858 |
| `e5_numero` | Numero | TEXT | 56.455 |
| `e5_parcela` | Parcela | TEXT | 476.592 |
| `e5_tipo` | Tipo | TEXT | 56.455 |
| `e5_cliente` | Cliente | TEXT | 353.873 |
| `e5_clifor` | Contraparte | TEXT | 56.260 |
| `e5_loja` | Loja | TEXT | 56.260 |
| `e5_valor` | Valor | DECIMAL | 0 |
| `e5_data` | Data | DATE | 0 |
| `e5_motbx` | Motivo de baixa | TEXT | 56.094 |
| `e5_vldesco` | Desconto | DECIMAL | 0 |
| `e5_seq` | Sequência | TEXT | 69.138 |
| `e5_banco` | Código do banco | TEXT | — |
| `e5_recpag` | Direção financeira | TEXT | — |
| `e5_tipodoc` | Tipo de documento | TEXT | 1.939 |

## 595 · Notas de saída

Item de nota de saída. F2 é cabeçalho e D2 é item. Partição por dia. 1.411.794 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `f2_filial` | Filial | TEXT | 0 |
| `f2_doc` | Documento | TEXT | 0 |
| `f2_serie` | Série | TEXT | 0 |
| `f2_emissao` | Data de emissão | DATE | 0 |
| `f2_cliente` | Cliente | TEXT | 0 |
| `f2_loja` | Loja | TEXT | 0 |
| `f2_valbrut` | Total bruto do documento | DECIMAL | 0 |
| `f2_tipo` | Tipo | TEXT | 0 |
| `f2_dtdigit` | Data de digitação | DATE | 1.411.789 |
| `f2_dupl` | Duplicata | TEXT | 667.486 |
| `f2_tpcompl` | Tipo de complemento | TEXT | 18.290 |
| `d2_cod` | Produto | TEXT | 0 |
| `d2_quant` | Quantidade | DECIMAL | 0 |
| `d2_total` | Total do item | DECIMAL | 0 |
| `d2_tp` | Tipo de item | TEXT | 0 |
| `d2_lotectl` | Controle de lote | TEXT | 17.479 |
| `d2_doc` | Documento | TEXT | 0 |
| `d2_sdoc` | Série documental | TEXT | 0 |
| `d2_cliente` | Cliente | TEXT | 0 |
| `d2_loja` | Loja | TEXT | 0 |
| `d2_numlote` | Número do lote | TEXT | 1.411.789 |
| `d2_dtvalid` | Data de validade | DATE | 161.413 |
| `d2_tes` | Tipo de entrada ou saída | TEXT | 0 |
| `d2_item` | Item | TEXT | 0 |
| `d2_um` | Unidade de medida | TEXT | 0 |
| `d2_grupo` | Grupo | TEXT | 5 |
| `d2_custo1` | Custo 1 | DECIMAL | 0 |
| `d2_custo2` | Custo 2 | DECIMAL | 0 |
| `d2_custo3` | Custo 3 | DECIMAL | 0 |
| `d2_custo4` | Custo 4 | DECIMAL | 0 |
| `d2_custo5` | Custo 5 | DECIMAL | 0 |

## 596 · Contas a receber

Título a receber. Confirmar tratamento da parcela ausente. Partição por dia. 209.103 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `e1_filial` | Filial | TEXT | 0 |
| `e1_prefixo` | Prefixo | TEXT | 390 |
| `e1_num` | Número do título | TEXT | 1 |
| `e1_parcela` | Parcela | TEXT | 134.381 |
| `e1_tipo` | Tipo | TEXT | 0 |
| `e1_cliente` | Cliente | TEXT | 0 |
| `e1_loja` | Loja | TEXT | 0 |
| `e1_valor` | Valor | DECIMAL | 0 |
| `e1_emissao` | Data de emissão | DATE | 0 |
| `e1_vencto` | Vencimento | DATE | 0 |
| `e1_vencrea` | Vencimento real | DATE | 0 |

## 611 · Clientes

Cliente e loja no cadastro atual. Partição por última versão. 54.475 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `a1_filial` | Filial | TEXT | 0 |
| `a1_cod` | Cliente | TEXT | 0 |
| `a1_loja` | Loja | TEXT | 0 |
| `a1_nome` | Nome · acesso restrito sugerido | TEXT | 0 |
| `a1_cgc` | Documento fiscal · acesso restrito sugerido | TEXT | 24 |
| `segmento` | Segmento | TEXT | 0 |
| `regional` | Regional | TEXT | 0 |

## 614 · Fornecedores

Fornecedor e loja no cadastro atual. Partição por última versão. 8.197 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `a2_cod` | Fornecedor | TEXT | 0 |
| `a2_loja` | Loja | TEXT | 0 |
| `a2_nome` | Nome · acesso restrito sugerido | TEXT | 0 |
| `a2_cgc` | Documento fiscal · acesso restrito sugerido | TEXT | 16 |

## 617 · Movimentos de estoque

Movimento de estoque. Validar sinais e estornos. Partição por dia. 1.098.539 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `d3_filial` | Filial | TEXT | 0 |
| `d3_tm` | Tipo de movimento | TEXT | 0 |
| `d3_cod` | Produto | TEXT | 0 |
| `d3_um` | Unidade de medida | TEXT | 0 |
| `d3_local` | Local | TEXT | 0 |
| `d3_op` | Ordem de produção | TEXT | 342.221 |
| `d3_lotectl` | Controle de lote | TEXT | 292.112 |
| `d3_doc` | Documento | TEXT | 1.160 |
| `d3_cf` | Código fiscal a confirmar | TEXT | 0 |
| `d3_quant` | Quantidade | DECIMAL | 0 |
| `d3_emissao` | Data de emissão | DATE | 0 |
| `d3_estorno` | Estorno | TEXT | 1.097.879 |
| `d3_custo1` | Custo 1 | DECIMAL | 0 |
| `d3_custo2` | Custo 2 | DECIMAL | 0 |
| `d3_custo3` | Custo 3 | DECIMAL | 0 |
| `d3_custo4` | Custo 4 | DECIMAL | 0 |
| `d3_custo5` | Custo 5 | DECIMAL | 0 |

## 619 · Saldos de estoque

Saldo de fechamento. Não somar saldos de datas diferentes. Partição por último dia do mês. 5.437.125 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `b9_filial` | Filial | TEXT | 0 |
| `b9_cod` | Produto | TEXT | 18 |
| `b9_local` | Local | TEXT | 35.412 |
| `b9_data` | Data | DATE | 0 |
| `b9_qini` | Quantidade inicial | DECIMAL | 0 |
| `b9_vini1` | Valor inicial 1 | DECIMAL | 0 |
| `b9_cm1` | Custo médio 1 | DECIMAL | 0 |
| `b9_vini2` | Valor inicial 2 | DECIMAL | 0 |
| `b9_vini3` | Valor inicial 3 | DECIMAL | 0 |
| `b9_vini4` | Valor inicial 4 | DECIMAL | 0 |
| `b9_vini5` | Valor inicial 5 | DECIMAL | 0 |
| `b9_cm2` | Custo médio 2 | DECIMAL | 0 |
| `b9_cm3` | Custo médio 3 | DECIMAL | 0 |
| `b9_cm4` | Custo médio 4 | DECIMAL | 0 |
| `b9_cm5` | Custo médio 5 | DECIMAL | 0 |

## 624 · Saldo por lote

Posição de estoque por lote no dia da captura. Partição por última captura de cada dia. 2.557 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `b8_filial` | Filial | TEXT | 1 |
| `b8_qtdori` | Quantidade original | DECIMAL | 0 |
| `b8_produto` | Produto | TEXT | 0 |
| `b8_local` | Local | TEXT | 1 |
| `b8_data` | Data | DATE | 0 |
| `b8_dtvalid` | Data de validade | DATE | 0 |
| `b8_saldo` | Saldo | DECIMAL | 0 |
| `b8_empenho` | Empenho | DECIMAL | 0 |
| `b8_origlan` | Origem do lançamento | TEXT | 134 |
| `b8_chave` | Chave | TEXT | 2.557 |
| `b8_lotectl` | Controle de lote | TEXT | 0 |
| `b8_numlote` | Número do lote | TEXT | 2.557 |
| `b8_qemppre` | Quantidade pré-empenhada | DECIMAL | 0 |
| `b8_qaclass` | Quantidade a classificar | DECIMAL | 0 |
| `b8_doc` | Documento | TEXT | 1 |
| `b8_serie` | Série | TEXT | 1.057 |
| `b8_clifor` | Contraparte | TEXT | 1.057 |
| `b8_loja` | Loja | TEXT | 1.057 |
| `b8_prclot` | Preço do lote | DECIMAL | 0 |
| `b8_item` | Item | TEXT | 2.557 |
| `b8_origem` | Origem | TEXT | 2.557 |
| `b8_dfabric` | Data de fabricação | DATE | 0 |
| `b8_sdoc` | Série documental | TEXT | 2.557 |

## 625 · Custo de estoque

Custo de estoque no dia da captura. Não somar custos unitários. Partição por última captura de cada dia. 29.879 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `b2_filial` | Filial | TEXT | 0 |
| `b2_local` | Local | TEXT | 4 |
| `b2_cod` | Produto | TEXT | 0 |
| `b2_cm1` | Custo médio 1 | DECIMAL | 0 |

## 629 · Vendas do site

Linha de venda do site. Conciliar com o 150 antes de consolidar receitas. Partição por dia. 174.311 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `data_emissao` | Data emissao | DATE | 0 |
| `pedido` | Pedido | TEXT | 0 |
| `cliente` | Cliente | TEXT | 0 |
| `cod_vendedor` | Cod executivo | TEXT | 1.791 |
| `produto` | Produto | TEXT | 0 |
| `qtd` | Quantidade | DECIMAL | 0 |
| `valor` | Valor | DECIMAL | 0 |
| `filial` | Filial | TEXT | 0 |
| `c6_local` | Local | TEXT | 0 |

## 630 · Meta de venda mensal

Meta de venda mensal. Granularidade comercial pendente de validação. Partição por primeiro dia do mês. 1.158.460 linhas.

| Campo | Interpretação | Tipo proposto | Vazios |
|---|---|---|---:|
| `zmt_filial` | Filial | TEXT | 0 |
| `zmt_ano` | Ano | TEXT | 0 |
| `zmt_mes` | Mes | TEXT | 0 |
| `zmt_region` | Região | TEXT | 6 |
| `zmt_codven` | Código de executivo | TEXT | 0 |
| `zmt_descve` | Descrição do executivo · acesso restrito sugerido | TEXT | 1 |
| `zmt_comerc` | Classificação comercial a confirmar | TEXT | 60.836 |
| `zmt_codprd` | Produto | TEXT | 0 |
| `zmt_dscprd` | Descrição do produto | TEXT | 0 |
| `zmt_metacx` | Meta em caixas | DECIMAL | 0 |
| `zmt_cnpj` | CNPJ da meta | TEXT | — |
| `zmt_metars` | Meta em reais | DECIMAL | 0 |
| `data` | Data | DATE | 0 |

### SI · Serviço de industrialização

Definição da empresa confirmada em 21/12/2026 para D1_TP do 589. Integra os tipos operacionais do PMP. O cadastro de tipos é configurável na tabela genérica 02 do Protheus. Referência [TOTVS, manutenção de tipos de produto B1_TIPO](https://centraldeatendimento.totvs.com/hc/pt-br/articles/33203524325527-Cross-Segmento-Backoffice-Linha-Protheus-SIGAEST-Como-incluir-ou-alterar-tipo-de-produto-B1-TIPO).

Na SE5, JR identifica juros e MT identifica multa. A conferência do PMP associa cada encargo a uma única baixa positiva do título na mesma data e sequência. Confere o valor original mais juros e multas, menos descontos e compensações, com a soma das baixas. A conferência usa o histórico inteiro. Somente as baixas elegíveis no período ponderam o prazo. Sem associação segura, o pagamento do encargo fica inconclusivo.

No cadastro de produtos, ME significa mercadoria para revenda e EM significa embalagem. Conferir códigos locais nas tabelas 02 e 05 da SX5 para produtos e espécies de título, respectivamente, e no cadastro de motivos para as baixas.

592 · E5_BANCO é o código bancário textual. E5_RECPAG indica recebimento (R) ou pagamento (P). Campos ausentes no histórico anterior à ampliação do leiaute exigem reextração.

630 · ZMT_CNPJ identifica o CNPJ informado na meta mensal. Texto com zeros à esquerda, de acesso restrito. Manter metas sem CNPJ e validar totais por mês antes de vincular cadastros.
