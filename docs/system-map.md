# Mapa do sistema Nexus 2.0

Este mapa é a referência de navegação do código ativo. Os diretórios e
responsabilidades abaixo descrevem o estado local atual; `__init__.py` que
aparecem em diretórios são marcadores de pacote.

## Backend

### API e composição

| Arquivo | Responsabilidade |
|---|---|
| `backend/app/api/v1/router.py` | Registra e agrupa os routers HTTP v1. |
| `backend/app/api/v1/dependencies.py` | Constrói e injeta dependências dos fluxos Bronze. |
| `backend/app/api/v1/planning_dependencies.py` | Constrói dependências do planejamento anual. |
| `backend/app/api/v1/schemas.py` | Contratos HTTP gerais, incluindo seleção de extrações. |
| `backend/app/api/v1/planning_schemas.py` | Contratos de entrada/saída da API de planejamento. |
| `backend/app/api/v1/serializers.py` | Converte entidades operacionais em respostas da API. |
| `backend/app/api/v1/routes/system.py` | Health check, telemetria operacional e endpoints de validação. |
| `backend/app/api/v1/routes/runs.py` | Cria/lista runs e expõe comparação de partições. |
| `backend/app/api/v1/routes/datasets.py` | Consulta datasets, partições e exportações Bronze. |
| `backend/app/api/v1/routes/bronze_imports.py` | Upload, histórico e leitura da importação bruta da Padronização. |
| `backend/app/api/v1/routes/products.py` | Consulta o catálogo materializado Silver de produtos. |
| `backend/app/api/v1/routes/planning.py` | Endpoints do ciclo anual de portfólio, forecast e orçamento. |
| `backend/app/bootstrap/api.py` | Monta a aplicação FastAPI e instala middleware/telemetria. |
| `backend/app/bootstrap/worker.py` | Inicializa polling, recuperação de leases, limpeza e execução de tarefas. |
| `backend/app/bootstrap/scheduler.py` | Entry point do scheduler opcional. |
| `backend/app/bootstrap/commands/materialize_inventory_silver.py` | Executa materialização de estoque fora do processo API. |
| `backend/app/bootstrap/commands/materialize_product_catalog_silver.py` | Executa materialização do catálogo 152. |
| `backend/app/bootstrap/commands/materialize_sales_order_silver.py` | Executa materialização das linhas 150. |
| `backend/app/bootstrap/commands/materialize_site_sales_silver.py` | Executa materialização das vendas do site 629. |
| `backend/app/core/settings.py` | Lê configuração e limites de serviço por ambiente. |
| `backend/app/core/database.py` | Cria engine, sessões SQLAlchemy e dependência de sessão. |
| `backend/app/core/telemetry.py` | Configura instrumentação OpenTelemetry do backend. |
| `backend/app/models.py` | Registro SQLAlchemy de catálogo, execuções/tarefas, imports, Silver e planejamento. |
| `backend/alembic/env.py` | Carrega configuração e metadata ORM para executar revisões Alembic. |
| `backend/alembic/script.py.mako` | Template para criar novas revisões Alembic. |

### Bronze: aplicação e integração

| Arquivo | Responsabilidade |
|---|---|
| `backend/app/modules/bronze/application/catalog.py` | Define relatórios, modos de extração e políticas de retenção. |
| `backend/app/modules/bronze/application/datasets.py` | Regras de consulta, paginação e exportação de datasets. |
| `backend/app/modules/bronze/application/extraction.py` | Executa uma tarefa de partição e publica artefato/metadata. |
| `backend/app/modules/bronze/application/extraction_worker.py` | Reivindica tarefas e coordena heartbeat, sucesso e falha. |
| `backend/app/modules/bronze/application/run_queue.py` | Valida pedidos e constrói runs com tarefas por partição. |
| `backend/app/modules/bronze/application/partitioning.py` | Gera datas alternadas e chaves de partição. |
| `backend/app/modules/bronze/application/schema_profiler.py` | Perfil de colunas e qualidade observada no Bronze. |
| `backend/app/modules/bronze/application/padronizacao_import.py` | Valida e registra o upload bruto da planilha. |
| `backend/app/modules/bronze/infrastructure/gobi/report_client.py` | Cliente HTTP/async para chamadas ao serviço Gobi. |
| `backend/app/modules/bronze/infrastructure/gobi/extractor.py` | Lê resposta Gobi em streaming e entrega linhas incrementalmente. |
| `backend/app/modules/bronze/infrastructure/persistence/dataset_repository.py` | Persistência do catálogo e metadados de partição. |
| `backend/app/modules/bronze/infrastructure/persistence/run_queue_repository.py` | Grava atomicamente run pai e tarefas filhas. |
| `backend/app/modules/bronze/infrastructure/persistence/extraction_run_repository.py` | Claim com lease, heartbeat, recuperação, progresso e fechamento do run. |
| `backend/app/modules/bronze/infrastructure/persistence/padronizacao_import_repository.py` | Persistência dos metadados e células da planilha. |
| `backend/app/modules/bronze/infrastructure/storage/local_jsonl_artifact_reader.py` | Leitura incremental de JSONL gzip. |
| `backend/app/modules/bronze/infrastructure/storage/local_jsonl_artifact_writer.py` | Escrita isolada em staging e publicação de JSONL gzip. |
| `backend/app/modules/bronze/infrastructure/storage/jsonl_fingerprint.py` | Hash e contagens calculados durante leitura/escrita. |
| `backend/app/modules/bronze/infrastructure/storage/orphaned_artifact_collector.py` | Remove artefatos órfãos respeitando leases e janela de segurança. |
| `backend/app/modules/bronze/infrastructure/export/excel_exporter.py` | Exportação de dados paginados para planilha. |

### Silver, planejamento e operações

| Diretório/arquivo | Responsabilidade |
|---|---|
| `backend/app/modules/silver/inventory/application/materializer.py` | Converte Bronze 624/625 em snapshots tipados por data. |
| `backend/app/modules/silver/inventory/infrastructure/persistence/repository.py` | Substituição transacional e consulta de snapshots de estoque. |
| `backend/app/modules/silver/products/application/materializer.py` | Materializa o catálogo 152 e seu manifesto de qualidade. |
| `backend/app/modules/silver/products/application/product_code.py` | Normalização/validação específica de código de produto. |
| `backend/app/modules/silver/products/infrastructure/persistence/repository.py` | Persistência e consulta de versões do catálogo de produtos. |
| `backend/app/modules/silver/sales/orders/application/materializer.py` | Materializa ocorrências do report 150. |
| `backend/app/modules/silver/sales/orders/infrastructure/persistence/repository.py` | Persistência e leitura de linhas 150. |
| `backend/app/modules/silver/sales/site_sales/application/materializer.py` | Materializa registros do report 629. |
| `backend/app/modules/silver/sales/site_sales/infrastructure/persistence/repository.py` | Persistência e leitura de registros 629. |
| `backend/app/modules/planning/application/service.py` | Orquestra ciclo anual, portfólio, forecast e orçamento. |
| `backend/app/modules/planning/application/forecasting.py` | Gera e avalia baselines quantitativos de forecast. |
| `backend/app/modules/operations/application/refresh_policy.py` | Define janela e seleção de relatórios de atualização. |
| `backend/app/modules/operations/application/snapshot_refresh_scheduler.py` | Enfileira atualizações agendadas; só roda com opt-in. |

## Frontend

| Arquivo | Responsabilidade |
|---|---|
| `frontend/src/main.tsx` | Inicializa a aplicação React. |
| `frontend/src/App.tsx` | Navegação e composição das áreas funcionais. |
| `frontend/src/styles.css` | Tokens, layout, responsividade e estilos globais. |
| `frontend/src/types.ts` | Tipos compartilhados de dados e respostas da API. |
| `frontend/src/shared/api/client.ts` | Cliente HTTP, tratamento de respostas e chamadas de API. |
| `frontend/src/shared/formatters.ts` | Formatação de datas, números, tamanhos e valores exibidos. |
| `frontend/src/shared/hooks/useWorkbenchData.ts` | Estado e carregamento compartilhado da bancada. |
| `frontend/src/features/extractions/ExtractionPanel.tsx` | Seleção e disparo de extrações. |
| `frontend/src/features/extractions/ExtractionOverviewPanel.tsx` | Estado resumido de armazenamento e pipeline. |
| `frontend/src/features/extractions/ExtractionMonitorPanel.tsx` | Acompanhamento de execuções e progresso por relatório. |
| `frontend/src/features/extractions/PadronizacaoImportPanel.tsx` | Upload, histórico e prévia da planilha bruta. |
| `frontend/src/features/validation/ValidationPanel.tsx` | Perfil, comparação e exportação de dados Bronze. |
| `frontend/src/features/planning/AnnualPlanningPanel.tsx` | Workflow de planejamento anual. |
| `frontend/src/features/planning/PortfolioImpactPanel.tsx` | Impacto de alterações no portfólio sobre o planejamento. |
| `frontend/src/features/planning/portfolioPresentation.ts` | Agrupamento e apresentação do portfólio no cliente. |

## Banco, migrações e observabilidade

| Caminho | Responsabilidade |
|---|---|
| `backend/alembic/versions/0001`–`0010` | Evolução inicial de catálogo, Silver e comparações; mantida como histórico. |
| `backend/alembic/versions/0011_retire_558_and_unimplemented_schema.py` | Remove schema sem workflow e fonte aposentada; migration histórica destrutiva. |
| `backend/alembic/versions/0012`–`0016` | Planejamento, catálogo 152, Padronização, merge e data de snapshot. |
| `backend/alembic/versions/0017_durable_partition_tasks.py` | Cria fila durável por partição; revisão local aplicada, sem backfill de runs ativos. |
| `docker-compose.yml` | PostgreSQL, migration, API, workers, UI, scheduler opcional e comandos Silver. |
| `docker-compose.observability.yml` | Collector, Prometheus, Grafana e Tempo para desenvolvimento local. |
| `observability/otel-collector.yaml` | Recepção e encaminhamento de métricas/traces. |
| `observability/prometheus.yml` | Scrape de métricas da stack. |
| `observability/tempo.yaml` | Armazenamento de traces local. |
| `observability/grafana/provisioning/datasources/datasources.yaml` | Datasources provisionados. |
| `observability/grafana/provisioning/dashboards/` | Provisionamento do dashboard operacional Bronze. |

## Testes

| Arquivo | Escopo verificado |
|---|---|
| `backend/tests/api/test_api.py` | Validação do contrato de criação/listagem de runs e conflitos. |
| `backend/tests/api/test_bronze_imports.py` | Upload, histórico e prévia da importação bruta. |
| `backend/tests/api/test_extraction_metrics.py` | Consulta e validação das métricas Gobi/linhas Bronze. |
| `backend/tests/api/test_system_metrics.py` | Health check e métricas de estado operacional. |
| `backend/tests/api/test_validation_api.py` | Endpoints de perfil e validação de datasets. |
| `backend/tests/modules/bronze/test_artifact_reader.py` | Leitura incremental dos artefatos JSONL gzip. |
| `backend/tests/modules/bronze/test_catalog.py` | Catálogo de reports e políticas. |
| `backend/tests/modules/bronze/test_dataset_query_service.py` | Consulta paginada, preview e exportação. |
| `backend/tests/modules/bronze/test_dataset_repository.py` | Persistência/consulta de partições Bronze. |
| `backend/tests/modules/bronze/test_extraction_run_repository.py` | Claims, leases, transições, recuperação e agregação de runs/tarefas. |
| `backend/tests/modules/bronze/test_extraction_service.py` | Extração de partição, staging e publicação. |
| `backend/tests/modules/bronze/test_extraction_worker.py` | Heartbeat, sucesso e falha do worker. |
| `backend/tests/modules/bronze/test_gobi_extractor.py` | Streaming, datas, respostas e retries da integração Gobi. |
| `backend/tests/modules/bronze/test_orphaned_artifact_collector.py` | Coleta segura de arquivos órfãos. |
| `backend/tests/modules/bronze/test_padronizacao_import.py` | Validação e armazenamento da planilha original/células. |
| `backend/tests/modules/bronze/test_partitioning.py` | Geração e ordem alternada de datas. |
| `backend/tests/modules/bronze/test_postgres_worker_integration.py` | Integração real de repositório/worker; requer PostgreSQL isolado. |
| `backend/tests/modules/bronze/test_publication_recovery.py` | Recuperação de publicação e preservação de artefatos válidos. |
| `backend/tests/modules/bronze/test_run_queue_service.py` | Seleção, validação e criação atômica de runs/tarefas. |
| `backend/tests/modules/bronze/test_schema_profiler.py` | Perfil de colunas e métricas de qualidade. |
| `backend/tests/modules/bronze/test_storage.py` | Escrita, leitura e fingerprints JSONL gzip. |
| `backend/tests/modules/operations/test_snapshot_refresh_scheduler.py` | Política de janela e enfileiramento periódico de snapshots. |
| `backend/tests/modules/planning/test_annual_planning_service.py` | Ciclo anual, portfólio, forecast e orçamento. |
| `backend/tests/modules/planning/test_forecasting.py` | Algoritmos baseline e avaliação temporal de forecast. |
| `backend/tests/modules/silver/inventory/test_inventory_silver.py` | Materialização e substituição dos snapshots 624/625. |
| `backend/tests/modules/silver/products/test_product_catalog_silver.py` | Catálogo Silver 152 e manifesto de duplicatas/conflitos. |
| `backend/tests/modules/silver/products/test_product_code.py` | Regra de código de produto. |
| `backend/tests/modules/silver/sales/test_sales_order_silver.py` | Materialização das ocorrências do report 150. |
| `backend/tests/modules/silver/sales/test_site_sales_silver.py` | Materialização dos registros do report 629. |
- Os testes PostgreSQL usam `NEXUS2_TEST_DATABASE_URL` isolado; não aponte a
  suíte para a base de trabalho.

## Limite da documentação

Diretórios antigos do projeto na raiz do repositório não fazem parte do runtime
Nexus 2.0 em `nexus2/`. Este mapa não os apaga nem os declara seguros para
remoção. A migration aplicada localmente não foi aplicada no servidor.
