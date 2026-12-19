# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- Administradores operam extrações, pipelines e acessos individuais.
- Profissionais de S&OP revisam o portfólio anual, geram o forecast e ajustam ou aprovam o orçamento.

## Product Purpose

Operar os pipelines de dados e o ciclo anual de S&OP da Linea Alimentos, desde a seleção do portfólio até o orçamento, com decisões rastreáveis por ciclo.

## Positioning

O portfólio parte da movimentação real dos relatórios 150 e 629; os dados de cadastro organizam os candidatos, mas não incluem automaticamente todos os produtos no ciclo.

## Operating Context

- Relatórios parametrizados por data: 589, 617, 619, 590, 596, 595, 592, 150 e 629.
- Snapshots: 152, 614, 188, 624, 625, 611 e 591. Os reports 624 e 625 mantêm um retrato por dia; os demais representam o estado atual.
- O scheduler está implementado para atualizar todos os 16 relatórios a cada 30 minutos; permanece desativado por padrão até a conclusão e aprovação do sistema. Quando habilitado, os temporais usam janela móvel de três meses e preservam o histórico anterior.
- No S&OP, a equipe revisa produtos elegíveis por categoria e segmento, gera forecast para 12 meses e trabalha o orçamento como etapa separada.
- A gestão de acesso é individual por usuário; dados hierárquicos do report 188 poderão apoiar decisões futuras.

## Capabilities and Constraints

- Começar com uma base limpa, sem replicar o banco de dados legado; preservar os contratos da API de extração existentes.
- Relatórios históricos devem cobrir dados desde 2021. A atualização automática reconsulta a janela móvel a partir do primeiro dia do mês iniciado três meses antes; partições históricas anteriores são preservadas. Snapshots atuais substituem a versão anterior; somente 624 e 625 preservam uma partição por dia, substituída a cada nova execução diária.
- O report 150 (`qtpedido`) é a série usada no forecast. O report 629 define elegibilidade e não deve ser somado ao volume previsto.
- Categoria e segmento vêm do cadastro de produtos. Para o drilldown do portfólio, o usuário confirmou `Cod. Grupo` (report 152) como campo de Segmento.
- Ações de categoria ou segmento afetam produtos elegíveis daquele grupo. Inclusão manual é sempre por SKU, nunca por categoria ou segmento.
- O drilldown do portfólio termina no produto/SKU; não há drilldown por documento nesta tela.
- Priorizar baixo uso de memória e carregamento rápido, mantendo tabelas extensas navegáveis sem expandir a rolagem da página inteira.

## Brand Commitments

- Produto interno da Linea Alimentos; usar somente ativos oficiais da marca quando houver arquivo aprovado.
- A embalagem em forma de gota pode inspirar detalhes gráficos, sem substituir ou redesenhar o logotipo oficial.

## Evidence on Hand

- Os relatórios Gobi citados acima e dados de cadastro de produto são as fontes do pipeline.
- O frontend atual contém o fluxo de portfólio, forecast e orçamento.
- Não foi localizado um arquivo de logotipo oficial nos diretórios de assets do frontend; não fabricar um substituto.
- A entidade “documento” não faz parte do drilldown atual do portfólio.

## Product Principles

- Preservar a semântica e a linhagem de cada fonte; elegibilidade não é volume de forecast.
- Manter decisões e inclusões manuais no nível do SKU, permitindo ações agrupadas por categoria e segmento apenas sobre seus produtos elegíveis.
- Separar aprovações do portfólio, forecast e orçamento.
- Priorizar operação rastreável, baixo consumo de memória e resposta rápida.
