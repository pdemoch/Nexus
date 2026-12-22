<div align="center">

# NEXUS
### Connected intelligence. Integrated business planning.

**Da demanda ao caixa: uma visão integrada para decisões empresariais.**

[Portfólio e demonstração](https://pdemoch.github.io/#nexus) · [Arquitetura](NEXUS_SPEC.md) · [Design](DESIGN.md)

</div>

## O problema que resolvemos

Planejamento fragmentado cria decisões conflitantes: vendas projeta demanda, produção enfrenta restrições, compras compromete capital e finanças recebe os impactos tarde demais. Nexus nasce para conectar essas decisões em um ciclo IBP rastreável, com uma base de dados reconciliada e inteligência aplicada.

## Visão de produto

| Domínio | Capacidade planejada |
|---|---|
| Demanda | Forecast anual, ciclo S&OP, comportamento estatístico de compra por cliente e produto |
| Inteligência preditiva | Machine learning, backtesting, FVA, Bias e WMAPE; aprendizado contínuo com validação |
| Supply | Capacidade produtiva, sequenciamento com restrições, MRP, aquisição de materiais e estoque |
| Execução | Entrada de insumos, apontamentos de produção, pedidos, clientes e S&OE por exceção |
| Finanças | Custos, faturamento, margem, projeção de caixa e análise financeira em cada etapa do S&OP |
| Capital de giro | PMR, PMP, PME e CCC (PME + PMR − PMP) integrados aos cenários de demanda |
| Agentes | Integração planejada com a Forja para análise, recomendação e validação supervisionada |

```mermaid
flowchart LR
 D[Demanda e forecast] --> S[S&OP]
 S --> P[Capacidade e produção]
 P --> M[MRP e compras]
 M --> E[Estoque e execução]
 E --> O[S&OE]
 O --> D
 S --> F[Margem e caixa]
 P --> F
 M --> F
 E --> F
 A[Forja: integração planejada] -.-> D
 A -.-> S
```

## Tecnologia a serviço do negócio

A fundação atual inclui ingestão de 17 fontes, arquitetura Bronze/Silver/Gold, reconciliação, catálogo analítico, exploração de dados e prévias financeiras de PMR/PMP. Python, FastAPI, Docker, PostgreSQL, DuckDB, Parquet, Grafana e Prometheus sustentam a arquitetura. O frontend utiliza uma identidade de conexões em azul profundo e verde-água, com navegação por contexto, detalhamento progressivo e movimento reduzido. MCP e agentes são parte da evolução planejada, não funcionalidades comprovadas nesta versão.

**Maturidade:** fundação de dados e análises financeiras implementadas conforme documentação; IBP completo, otimização, ML contínuo e integração operacional de agentes em roadmap. Não há promessa de resultados financeiros mensurados.

## Segurança e implantação

Ambiente local, não destinado à exposição pública. A autenticação de aplicação ainda precisa ser implementada antes de qualquer implantação compartilhada. O portfólio utiliza exclusivamente dados fictícios.

## Guia técnico existente

# Nexus
O [painel de engenharia](http://localhost:5174/) acompanha as 17 fontes da Gobi da Bronze à Silver. Configure .env a partir de .env.example com credenciais próprias. Execute `docker compose build worker silver api` e depois `docker compose up -d --no-build`. Em instalação nova, abra [Extrações](http://127.0.0.1:5174/extracoes.html) e clique em Iniciar carga. A agenda persiste entre reinícios. Mantenha o Docker em execução.

O [Grafana](http://127.0.0.1:3000/d/nexus-bronze) usa admin e GRAFANA_ADMIN_PASSWORD na primeira instalação. O Prometheus consulta a API internamente. A interface é local, sem autenticação de aplicativo. Não exponha as portas à rede.

Os volumes nexus_metadata e nexus_bronze guardam respectivamente o PostgreSQL e os arquivos JSON gzip. Faça backup de ambos com a extração parada. Não use down -v para reiniciar.

## Catálogo
O [dicionário dos 17 relatórios](DICIONARIO.md) documenta campos, chaves e cobertura. As [regras de relacionamento](RELACIONAMENTOS.md) descrevem os riscos de somar valores em duplicidade e como repetir a análise.

## Silver do relatório 150
O serviço silver lê a Bronze em modo somente leitura. O volume nexus_silver contém arquivos mensais /silver/150/AAAA-MM.parquet e status.json. A cada cinco minutos após terminar uma passagem, consulta o inventário da Bronze e processa alterações. Consulte os resultados com `docker compose logs --tail 5 silver`. Para validar as contagens e as somas diárias das 11 medidas numéricas em relação à Bronze, execute `docker compose exec -T silver python check_silver.py`. Durante cargas concorrentes, uma alteração recente pode entrar na próxima passagem.

O catálogo DuckDB fica em /silver/nexus.duckdb no volume da Silver. A visão vendas_150 relaciona pedidos, clientes, hierarquia comercial e produtos. Para análises use vendas_150, que obtém os atributos de clientes e produtos dos cadastros atuais. Use hierarquia_comercial e vendas_150 com gerente_cod, gerente_nome, coordenador_cod, coordenador_nome, executivo_cod e executivo_nome. Os campos originais de supervisor e vendedor continuam na tabela hierarquia. Os arquivos mensais preservam os campos recebidos para reconciliação. Para verificar as junções e a última posição de cada produto no arquivo original, execute `docker compose run --rm --no-deps -T silver python check_catalog.py`.

Execute `docker compose exec worker python -m unittest` para validar o calendário. Veja [especificação](NEXUS_SPEC.md).

## Exploração local
Abra [Explorar](http://localhost:5174/#explorar/150/silver) para selecionar relatório e referência. Consulte o [mapa](http://localhost:5174/#mapa) e a [qualidade](http://localhost:5174/#qualidade). O serviço silver-reports complementa silver com 12 fontes. Para reconciliar essas fontes por dia, execute `docker compose run --rm --no-deps -T silver python check_reports.py` após a sincronização.

No Explorador, selecione camada e referência e aplique a pesquisa antes de clicar em Excel. O arquivo .xlsx inclui todas as páginas da seleção. Datas seguem dia/mês/ano e números usam os separadores regionais do Excel (1.234,56 em pt-BR). Valores que excedem 15 dígitos significativos são preservados como texto para evitar arredondamento. A exportação é local e pode incluir dados pessoais.

Em Extrações, use Intervalo e depois Alterar intervalo → Limpar para remover o filtro. No Explorador, ajuste De e Até e clique em Aplicar. Último mês restaura o período padrão, do primeiro dia do mês à última data disponível até o fechamento do ciclo. Os dois limites são inclusivos. A consulta não altera a agenda. Os cadastros que guardam somente a versão atual ficam fora das consultas por intervalo.

## Auditoria financeira local
Com a Silver publicada, execute em PowerShell na raiz do Nexus. A planilha interna em `data/auditoria/financeiro.xlsx` inclui detalhes de documentos e permanece fora do Git. Feche a planilha antes de gerar uma nova versão.

```powershell
New-Item -ItemType Directory -Force data/auditoria
docker compose build api
docker run --rm --network none --memory 1400m -v nexus_silver:/silver:ro -v "${PWD}\backend:/srv:ro" -v "${PWD}\data\auditoria:/out" nexus-api:local python -u finance_audit.py
```

## Gold financeira
Abra [Financeiro](http://localhost:5174/#financeiro) para consultar a prévia de PMR e PMP. A imagem da API é compartilhada pelo serviço gold. Para atualizar uma instalação existente, execute `docker compose build api` e `docker compose up -d --no-deps --no-build api gold`. Após a publicação, execute `docker compose exec -T api python check_finance.py` para conferir a ponderação e o detalhamento. O volume nexus_gold é local e contém dados financeiros restritos.

Em Painel Financeiro, abra [PMR](http://localhost:5174/#financeiro/pmr) ou [PMP](http://localhost:5174/#financeiro/pmp). No PMR, abra Conceito para consultar as regras e use a legenda para mostrar ou ocultar séries. Selecione a razão social e depois o documento para consultar baixas e itens. O Excel exporta o recorte aplicado. A coluna peso contém o valor incluído no PMR. Após atualizar esta versão, recrie também o serviço gold para publicar os novos campos antes de abrir o painel.

Em Critérios e filtros, marque os tipos que terão peso. Use os grupos abaixo para restringir os registros e clique em Gerar PMR. Restaurar caixa seleciona VL e BL. Tipos adicionais geram uma simulação. As descrições editadas ficam apenas no navegador. O tipo de produto seleciona a nota inteira quando algum item corresponde.

Escolha os meses e, se desejar, pesquise um cliente ou documento. O PMR usa exclusivamente a média dos dias da emissão do título até a baixa, ponderada pelo valor recebido. O painel e o Excel usam a mesma regra, sem seleção de cenários. Abra a linha do cliente e depois a nota para conferir a movimentação completa e os itens. Passe o mouse ou use Tab sobre os gráficos.

No PMR, abra um cliente, selecione um tipo de baixa e expanda o documento. A coluna Efeito no PMR indica a participação de cada grupo. Conferir vínculo abre o movimento sem associar um título incerto. Ao atualizar uma instalação anterior, recrie a Gold antes da API para disponibilizar as colunas de auditoria.

No PMR, abra Comparativo logo abaixo de Conceito. A tabela recalcula o Nexus original sobre a base de hoje e mostra o efeito da mudança no prazo e nos valores. A coluna atual coincide com o painel. Para atualizar instalações anteriores, publique a Gold com peso_original e dias_original antes da API e execute python check_finance.py no serviço api.

No painel de PMR, abra Todas as regionais, marque uma ou mais e clique em Gerar PMR. Para entender uma decisão, passe o mouse em Entra ou Fora no dossiê, ou navegue com Tab. Escape fecha a explicação.

No [PMP](http://localhost:5174/#financeiro/pmp), selecione os meses de pagamento e os tipos de produto da nota. Abra o fornecedor, a baixa e o documento para conferir o título e os itens. Os painéis mostram dias inteiros e preservam a precisão dos cálculos. Após atualizar, publique a Gold com os novos campos de fornecedores antes de iniciar a nova API. Rode `docker compose exec -T api python check_finance.py`.
