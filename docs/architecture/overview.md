# Arquitetura em execução

## Topologia

Nexus 2.0 é hoje um monólito modular com processos separados por função:

```text
React/Vite -> FastAPI v1 -> PostgreSQL
                   |           |
                   +-> fila de runs e tarefas duráveis
Gobi -> streaming -> workers -> artefatos Bronze JSONL gzip
                                -> metadados/linhagem PostgreSQL
Bronze -> comandos de materialização -> tabelas Silver PostgreSQL
API/workers -> OpenTelemetry Collector -> Prometheus/Grafana/Tempo
```

O Compose local também define scheduler opcional e comandos de materialização
executados sob demanda. A aplicação não é distribuída em microsserviços; os
limites de módulo ficam em `backend/app/modules/`.

## Pipeline Bronze concorrente

Um pedido da API cria um run pai por relatório e uma tarefa durável por data,
numa única transação. As datas recebem sequência alternada entre as pontas do
intervalo para que a concorrência consulte datas mais antigas e recentes desde
o começo do run.

Workers independentes reivindicam tarefas usando leases persistidos. Cada
worker executa apenas uma requisição Gobi por vez; no stack local com 18
réplicas, o limite teórico de requisições simultâneas é 18. Isso não garante
que a Gobi entregará 18 respostas em paralelo nem que cada worker terá a mesma
latência. O benchmark local mede o sistema sob esta configuração.

No ensaio local de 16/12/2026, nove relatórios foram executados juntos para 107
datas cada (963 tarefas). Todos concluíram, com uma resposta HTTP 200 por
tarefa e sem retries. Oito runs terminaram entre 3m53s e 3m57s; o 619 levou
7m06s. Esse resultado mede apenas esta janela, ambiente, rede e resposta da
Gobi; não substitui capacidade ou latência acordada para produção.

O corpo da resposta Gobi é lido em streaming e gravado por tarefa em JSONL
gzip. A tarefa publica seu arquivo isolado e atualiza catálogo, contagens,
hashes e linhagem após conclusão. O progresso agregado avança somente após
sucesso. Erros, leases vencidos, retries e tarefas já em execução são
consolidados no run pai; uma partição válida anterior permanece referenciada
quando a nova tentativa falha.

Tarefas pendentes são recuperadas até o limite configurado de tentativas.
Staging e arquivos órfãos são coletados com proteção para execuções ativas e
janela de segurança. A migration `0017` adiciona o modelo durável e impede
migração enquanto existirem runs em fila ou execução; ela não faz backfill.

## Persistência e camadas

### Bronze

- JSONL gzip por report e partição em `data/bronze`.
- PostgreSQL armazena catálogo, runs, tarefas, metadados de partição,
  comparações, linhagem e estado de importação.
- A planilha Padronização original fica como artefato; células brutas da aba
  `Plano de paletização` ficam em tabelas relacionais para leitura paginada.
- Não se replica o histórico JSON em tabelas PostgreSQL; não se deduplica a
  origem por igualdade de payload.

### Silver

Materializadores ativos: cadastro de produtos 152, linhas de pedidos 150,
vendas do site 629 e snapshots de estoque 624/625. Cada domínio tem
materializador e repository próprios; são preservadas linhagem e ocorrências
de origem.

Não há materializador Silver para 589, 590, 592, 595, 596, 617 ou 619. As
extrações dessas fontes permanecem Bronze até definir e testar o grão e as
regras.

### Gold e planejamento

Ainda não existe uma camada Gold integrada ou star schema geral. O planejamento
anual é um workflow transacional separado com portfólio versionado, forecast
quantitativo e orçamento rascunho. Não misturar o orçamento com tabelas de
origem nem inferir relações entre os reports 150 e 629.

## Snapshots, agendamento e scheduler

Relatórios temporais: `150`, `589`, `590`, `592`, `595`, `596`, `617`, `619` e
`629`, com partição diária. Snapshots `152`, `188`, `591`, `611` e `614`
substituem `current`. Relatórios 624 e 625 mantêm a última captura bem-sucedida
por data local, independentemente um do outro.

O scheduler está no código, mas não sobe no Compose padrão. Ele exige o perfil
`scheduled` e `PIPELINE_SCHEDULER_ENABLED=true`; não foi usado no benchmark
manual. Ao iniciar, cada fluxo deve evitar criar trabalho duplicado para
relatórios já ativos.

## Dados e memória

Leitores e escritores Gobi/JSONL são incrementais. Linhas de XLSX são lidas em
modo somente leitura; materializadores usam lotes limitados. Durante o
benchmark, os workers ficaram aproximadamente entre 64,7 e 68,4 MiB por
container em amostras pontuais. Grafana permaneceu perto de 284 MiB do limite
de 384 MiB. As amostras não representam média nem pico garantido; CPU, buffers
de rede e concorrência de produção continuam exigindo medição própria.

O estado local contém dados e volumes persistentes. Não é uma base vazia e não
há procedimento de reset autorizado por este documento. Confira
[status local](../project-status.md) para a linha de base e as medições do
benchmark.

## API, frontend e rede local

- Vite/React: `127.0.0.1:5174`.
- FastAPI: `127.0.0.1:8001`; health check em `/api/v1/health`, Swagger em
  `/docs`.
- PostgreSQL: host `127.0.0.1:5434`, container `5432`.
- Grafana: `127.0.0.1:3000`; Prometheus e Tempo ficam na rede Docker conforme
  `docker-compose.observability.yml`.
- Dentro do Compose, o proxy do frontend acessa `http://api:8000`; no host, use
  o endereço publicado `http://127.0.0.1:8001`.

Telemetria é da API/workers; isso não significa que cliques ou navegação no
browser sejam monitorados. Grafana é uma visualização de observabilidade, não
o estado autoritativo da fila. PostgreSQL mantém os estados operacionais.

## Migrations e implantação

Revisão local verificada após atualização: `0017_durable_partition_tasks`.
Migrations são aplicadas automaticamente pelo serviço `migrate` no Compose.
Confirme o alvo de banco e que a fila está drenada antes de iniciar uma
atualização de schema.

O Compose é configuração de desenvolvimento local, não uma arquitetura de
produção. Servidor, backup, segredos, limites de recursos, rede e política de
deploy precisam ser avaliados em separado. Nenhuma migration ou extração desta
etapa foi aplicada ao servidor.
