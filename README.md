# Nexus · Planejamento anual de demanda

Aplicação desktop local. Para iniciar, configure as chaves do arquivo .env a partir de .env.example. Mantenha o arquivo privado. Execute `docker compose up -d --build --wait` e abra [o Nexus](http://127.0.0.1:5174). Use `docker compose stop` para parar. O projeto Docker nexus-anual cria um PostgreSQL próprio. Não há dependência de agente de desenvolvimento.

## Primeiro ciclo

Selecione o ano do plano. Em **Dados de origem**, baixe o modelo Excel. A aba Vendas possui três exemplos e exige uma linha por SKU, nome, segmento, categoria, 12 quantidades mensais do ano anterior e o volume anual do site. Um mês em branco é inválido. A importação substitui os volumes do ano-base. Use um ciclo separado para exemplos. A aprovação do portfólio congela a seleção e o orçamento aprovado fica bloqueado.

A Gobi pode carregar o cadastro 152 e os relatórios mensais 150 e 629, um mês fechado por vez. As chamadas acontecem apenas por solicitação. A primeira carga 629 substitui o agregado anual do site do Excel. O site entra na elegibilidade, sem somar seu volume ao histórico de pedidos.

Veja o [contrato do produto](NEXUS_SPEC.md). Para testar o backend use `docker compose exec -T app python -m unittest`. A interface é servida junto com a API. O escopo atual é um operador local, sem publicação na internet.
