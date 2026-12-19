# Nexus 2.0

Aplicação local-first para extração Gobi, preservação Bronze e materialização
Silver por domínio. A implementação atual é um monólito modular em API,
workers, scheduler opcional e comandos; ainda não é a arquitetura de produção
do servidor.

## Estado local

- Migração local em `0017_durable_partition_tasks`.
- 18 workers configurados para tarefas de partição; scheduler desligado.
- Benchmark local concluído: nove relatórios temporais, 963 partições,
  628.836 linhas, 963 respostas HTTP 200 e nenhum retry/falha, no intervalo
  `2026-09-01`–`2026-12-16`. O processamento paralelo terminou em ~7m06s; o
  report 619 foi o mais lento (~7m06s). Os detalhes e limites da medição estão
  em [status local](docs/project-status.md).
- O banco local contém dados Bronze/Silver e não é uma base vazia. Não apagar
  volumes, artefatos nem histórico para repetir o benchmark.
- O servidor não foi alterado.

## O que está implementado

- Bronze por relatório e partição, com respostas Gobi em streaming para JSONL
  gzip, catálogo e linhagem no PostgreSQL.
- Runs temporais com tarefas duráveis por data, leases, recuperação e
  progresso agregado. As datas são atribuídas alternando as pontas do
  intervalo para distribuir as chamadas concorrentes ao longo do período.
- Snapshots `current` e histórico diário independente para 624/625.
- Materializadores Silver para catálogo 152, pedidos 150, vendas do site 629 e
  snapshots de estoque 624/625.
- Importação bruta da planilha Padronização e workflow inicial de planejamento
  anual (portfólio, forecast quantitativo e orçamento em rascunho).
- Instrumentação local da API/workers com OpenTelemetry, Prometheus, Grafana e
  Tempo.

Não há ainda um star schema/Gold integrado, materializadores para os outros
relatórios temporais, IAM/acesso usuário a usuário, hierarquia comercial ou
servidor MCP. Consulte [contratos atuais](docs/data/current-contracts.md) e o
[mapa completo do código](docs/system-map.md).

## Executar localmente

Requisitos: Docker Desktop com engine Linux ativo, acesso à Gobi e token válido.
Configure os segredos localmente em `.env`; nunca imprima nem versione esse
arquivo. Para manter a escala aprovada no ambiente local, use
`WORKER_REPLICAS=18`.

```powershell
Copy-Item .env.example .env
$env:WORKER_REPLICAS = '18'
docker compose -f docker-compose.yml -f docker-compose.observability.yml up -d --build --scale worker=18
```

Endereços locais:

- Interface: `http://127.0.0.1:5174`
- API e Swagger: `http://127.0.0.1:8001` e `http://127.0.0.1:8001/docs`
- PostgreSQL: `127.0.0.1:5434`
- Grafana: `http://127.0.0.1:3000`

O Compose aplica migrations antes da API. Confira sempre a base e revisão
Alembic antes de subir serviços. Não use `docker compose down -v`: isso apaga
volumes persistentes.

O scheduler não faz parte da stack padrão. Não inicie o perfil `scheduled` sem
aprovação explícita; o benchmark atual é manual e cobre somente os relatórios
temporais. Para consultas de saúde, use `/api/v1/health`.

## Desenvolvimento e validação

Backend, a partir de `nexus2`:

```powershell
Push-Location .\backend
try { python -m pytest -q } finally { Pop-Location }
```

Frontend:

```powershell
Push-Location .\frontend
try { npm run lint; npm run build } finally { Pop-Location }
```

Testes que exigem PostgreSQL precisam de um banco isolado em
`NEXUS2_TEST_DATABASE_URL`; nunca use a base local de trabalho. Consulte
[AGENTS.md](AGENTS.md) antes de alterar domínios, schema ou armazenamento.

## Documentação

- [Arquitetura e fluxo em execução](docs/architecture/overview.md)
- [Status local, validação e benchmark](docs/project-status.md)
- [Contratos de dados atuais](docs/data/current-contracts.md)
- [Mapa de arquivos e responsabilidades](docs/system-map.md)
