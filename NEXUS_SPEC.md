# Nexus 2.0 · Primeira entrega da reconstrução

19/12/2026. O objetivo é fechar o planejamento anual de demanda por SKU em desktop. Tecnologia inicial escolhida para reduzir dependências: FastAPI, PostgreSQL 16 e interface em JavaScript nativo. A definição visual está em DESIGN.md. O aplicativo pode ser instalado sem a FORJA.

## Contratos

- Uma linha de vendas agregada por fonte, período e SKU. A importação da aba Vendas é um novo contrato de Excel. Os 12 campos representam os meses do ano anterior. O site é um total anual independente.
- A API Gobi usa a autorização do ambiente. O cadastro 152 fornece descrição, segmento e categoria. As requisições temporais são diárias e agregadas por mês antes de publicar. Falhas interrompem a carga antes de substituir o mês. A fonte 150 usa produto e qtpedido. A fonte 629 usa produto e qtd.
- O portfólio inclui produtos com movimento positivo em qualquer fonte. A aprovação requer 12 meses de carga 150 e pelo menos um produto. A seleção, os rótulos e o histórico são congelados na aprovação.
- A previsão inicial repete o mesmo mês do ano anterior para cada SKU. Somente os pedidos do 150 alimentam a previsão. Um SKU exclusivo do site parte de zero. A primeira entrega não prevê por cliente.
- O orçamento parte da previsão e aceita ajustes mensais não negativos. Cada transição exige a revisão atual do ciclo. A aprovação é definitiva nesta versão. Os eventos gravam alterações e decisões.
- O banco começa vazio. O contrato SQL inicial está em backend/schema.sql. Alterações posteriores exigirão migração versionada. A revisão por projeto, limpeza do histórico e reversão de ciclos não são fornecidas nesta fase.

## Evidências e limites

Os testes automatizados cobrem a planilha modelo, rejeição de quantidades inválidas e leitura simulada do 629 em 28 partições. O catálogo 152 foi consultado na Gobi sem persistência e retornou 13.861 SKUs. A verificação no Edge usou outra base e a planilha fictícia. Foram conferidos portfólio, previsão sem dupla contagem, edição, persistência após recarga e aprovação.

Faltam testes reais dos relatórios 150 e 629, reconciliação de valores, análise de volume e desempenho, dados por cliente, modelos estatísticos comparados, reabertura de versões, permissões e operação multiusuário. A versão inicial não reproduz a fila histórica, a camada Bronze, o importador de paletização nem os demais relatórios do sistema anterior. Não habilitar agendamento automático antes de validar os contratos.
