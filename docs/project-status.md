# Status local do Nexus 2.0

**Data de referência:** 17/12/2026  
**Ambiente:** Docker Compose local; não representa o estado do servidor.

## Estado verificado

| Item | Estado/evidência |
|---|---|
| Banco/migration | PostgreSQL saudável; Alembic em `0017_durable_partition_tasks`. Migration aplicada localmente com a fila drenada, sem backfill. |
| API | Health check `http://127.0.0.1:8001/api/v1/health` respondeu `ok`, banco conectado e token Gobi configurado. |
| Workers | 18 containers worker em execução. Cada um processa uma tarefa de partição por vez. |
| Scheduler | Não iniciado; o benchmark foi enfileirado manualmente. |
| Fila após benchmark | 0 queued, 0 running; 84 runs concluídos visíveis pela API. |
| Benchmark temporal | Concluído: 9 runs, 107 partições por relatório (963 tarefas), intervalo 01/09–16/12/2026. |
| Observabilidade local | Grafana, Prometheus, Tempo e OpenTelemetry Collector em execução no Compose. |
| Dados locais | Há Bronze, Silver e dados relacionais preexistentes; a base não está limpa. Não remover volumes nem artefatos. |
| Servidor | Não alterado. |

O intervalo do benchmark corresponde à janela automática do app no dia do
enfileiramento, incluindo o mês corrente até a data local. Não é um intervalo
rolante de exatamente 90 dias.

### Auditoria de armazenamento — 17/12/2026

**Conclusão:** a inspeção não encontrou duplicação dos artefatos temporais nem
cache/staging acumulado da aplicação. Os arquivos atuais correspondem às
referências ativas do catálogo. A queda observada no espaço livre do host não
foi causada por crescimento persistente dos dados Bronze/PostgreSQL entre as
medições disponíveis.

| Medição | Resultado observado |
|---|---:|
| Partições temporais por report | 2.176 datas distintas por report, de 01/01/2021 a 16/12/2026. |
| Arquivos JSONL gzip | 19.591 arquivos; 165.270.000 bytes. |
| Referências no catálogo | 19.591; nenhuma referência sem arquivo e nenhum arquivo sem referência. |
| Diretórios de staging | 0. |
| Planilha original Padronização | 1 XLSX; 52.791 bytes. |
| Pasta Bronze total | 165.322.791 bytes incluindo a planilha original. |
| Banco PostgreSQL | 451.009.559 bytes; sem aumento em relação à leitura após o benchmark. |
| Linhas catalogadas / runs ativos | 11.017.197 / 0. |

Cada report temporal contém exatamente uma versão por data histórica. As
2.176 partições não são 2.176 reexecuções: são os dias únicos do histórico
desde 2021. O código de publicação troca a referência de uma partição depois
de completar a nova versão e remove o artefato anterior; testes de storage,
worker e recuperação passaram (7 testes). O scan de arquivos confirmou que
todos os 19.591 artefatos atuais estão referenciados, sem sobras órfãs.

Na comparação do benchmark com a publicação anterior, nenhuma das 963
partições era nova. 864 permaneceram idênticas e 99 tiveram conteúdo alterado
(82 no report 589 e 17 no 595); os outros sete relatórios ficaram idênticos.
O delta agregado de bytes da resposta foi zero e o tamanho gzip aumentou
somente 1.021 bytes. Isso confirma substituição de partições, não crescimento
por uma segunda cópia do intervalo.

O histórico de comparação é acumulado intencionalmente para registrar cada
execução: havia 22.503 linhas de comparação, 963 tarefas e 84 runs. As tabelas
de metadados medidas ocupavam cerca de 14,2 MB (`dataset_partitions`), 7,8 MB
(`extraction_partition_comparisons`), 1,45 MB (`extraction_partition_tasks`) e
0,26 MB (`extraction_runs`). Não explicam uma queda de centenas de MiB.

O espaço livre no C: caiu de 38.451.519.488 para 37.812.826.112 bytes entre
duas leituras (−638.693.376 bytes, cerca de 609 MiB), enquanto o catálogo,
artefatos e tamanho do banco permaneceram iguais após o benchmark. O último
run ocorreu em 16/12; na leitura de 17/12 não havia runs novos/ativos. Portanto
essa queda específica aconteceu sem crescimento dos dados da aplicação. A
causa no host ainda não foi isolada.

Antes da remoção autorizada, o Docker reportava 4,323 GB em imagens,
1,504 GB em volumes e 371,2 MB em build cache; a camada gravável dos containers
era somente ~270 KB. O volume `nexus_nexus_pgdata` tinha label do projeto
Compose legado `nexus`, criação em 09/04/2026 e nenhum container associado.
Foi removido após confirmação do usuário. O `docker system df` passou a mostrar
5 volumes ativos, 978,1 MB no total e nenhum volume reclaimable; o PostgreSQL
ativo permaneceu no volume separado `nexus2_nexus2_pgdata`. A API continuou
saudável, com 18 workers e fila vazia.

A remoção recuperou 526 MB dentro do armazenamento Docker, mas o espaço livre
do C: não aumentou imediatamente e o arquivo `docker_data.vhdx` continuou com
tamanho reportado de 21.047.017.472 bytes. Esse é o tamanho lógico reportado do
VHDX, não uma medição independente dos blocos físicos que ele ocupa; não foi
tentada compactação.

### Inventário de imagens Docker

Não havia imagens dangling/sem tag: as dez imagens listadas tinham ao menos um
container associado. Portanto não foi executado `docker image prune` nem
removida nenhuma imagem. O tamanho listado do backend se sobrepõe por camadas
compartilhadas; os 333 MB de cada papel não devem ser somados como dados
independentes.

| Imagem | Tamanho listado | Uso local |
|---|---:|---|
| `nexus2-api:latest` | 333 MB | API ativa; necessária ao frontend e aos endpoints. |
| `nexus2-worker:latest` | 333 MB | 18 workers ativos; necessários ao pipeline de extração. |
| `nexus2-migrate:latest` | 333 MB | Container de migration terminou com código 0; imagem usada ao iniciar/atualizar o schema. Compartilha camadas do backend. |
| `nexus2-snapshot-scheduler:latest` | 333 MB | Scheduler opcional, perfil `scheduled`; container está parado. Pode ser reconstruída se necessária, mas não é uma imagem órfã. |
| `postgres:16-alpine` | 420 MB | PostgreSQL ativo; necessário ao estado, catálogo e fila. |
| `node:20-alpine` | 194 MB | Frontend Vite ativo para desenvolvimento local; não é necessário para extrair em produção com frontend empacotado. |
| `grafana/grafana:13.4.0` | 2,02 GB | Grafana ativo; observabilidade/visualização, não requisito do processamento Bronze. É a maior imagem individual. |
| `prom/prometheus:v3.17.0` | 401 MB | Prometheus ativo; alimenta os painéis de métricas e gráficos operacionais. |
| `otel/opentelemetry-collector-contrib:0.167.0` | 526 MB | Collector ativo; recebe/encaminha métricas e traces. |
| `grafana/tempo:3.1.2` | 178 MB | Tempo ativo; armazenamento/consulta de traces. |

O grupo de observabilidade (Grafana, Prometheus, Collector e Tempo) é opcional
para extrair dados, mas desligá-lo reduz métricas e gráficos do ambiente local.
O Compose mantém esses serviços no overlay de observabilidade. O scheduler e
sua imagem também são opcionais enquanto o agendamento permanecer desligado.
Apagar imagens em uso só economizaria espaço ao parar/remover os containers e
exigiria baixá-las ou reconstruí-las no próximo uso; nenhuma foi removida.

Foi observada também uma ineficiência não relacionada a duplicação: a coleta
de órfãos percorreu o Bronze e levou 433,6 segundos, removendo zero arquivos.
Ela roda no startup e depois a cada hora; com quase 20 mil arquivos em um
volume bind do Windows, a verificação é custosa. O log coincide com a janela do
benchmark, portanto pode ter competido por I/O, embora não altere o espaço
persistido.

**Não houve exclusão de dados, volumes, imagens ou cache.** Antes de avançar
com uma nova carga Silver, recomenda-se otimizar o scan do coletor e capturar
uma medição antes/depois de uma extração pequena e controlada, incluindo o
espaço livre do host, tamanho de `data/bronze`, tamanho PostgreSQL e `docker
system df`. Não iniciar uma limpeza do volume legado sem identificar seu
conteúdo e obter confirmação.

### Resultado do benchmark

- **Janela:** 01/09/2026–16/12/2026, 107 datas por report.
- **Execução concorrente:** iniciou às 22:06:38 UTC e terminou às 22:13:44 UTC;
  tempo total de parede ~7m06s.
- **Resultado:** 963/963 tarefas completadas, 963 respostas Gobi HTTP 200,
  nenhuma falha e nenhum retry; cada tarefa teve `attempt_count=1`.
- **Volume:** 628.836 linhas, 210,08 MB de JSON UTF-8 antes de gzip e 8,28 MB
  publicados (aprox. 25:1 de compressão). Progresso da fila terminou em
  0 queued/0 running.
- **Tempo por run:** mediana 3m54s; oito relatórios ficaram entre 3m53s e
  3m57s. O 619 levou 7m06s.

| Report | Duração | Linhas | Bronze gzip |
|---|---:|---:|---:|
| 150 | 3m53s | 25.481 | 1,16 MB |
| 589 | 3m54s | 41.678 | 1,51 MB |
| 590 | 3m54s | 12.129 | 0,17 MB |
| 592 | 3m54s | 48.490 | 0,58 MB |
| 595 | 3m57s | 78.748 | 2,21 MB |
| 596 | 3m54s | 15.190 | 0,21 MB |
| 617 | 3m55s | 68.531 | 1,03 MB |
| 619 | 7m06s | 314.500 | 1,17 MB |
| 629 | 3m54s | 24.089 | 0,24 MB |

O 619 é o principal outlier: 104.988 linhas em 30/11 (293,99s), 104.669 em
30/09 (254,91s) e 104.843 em 31/10 (235,51s). Os outros 104 dias desse report
retornaram zero linhas. Essas três requisições começaram em momentos
diferentes e se sobrepuseram; a última terminou às 22:13:44 UTC. A evidência
aponta para datas de fechamento com grande volume, não para falta de workers
durante o restante do ciclo.

**Recursos observados em amostras de `docker stats`:** workers ficaram em
aproximadamente 64,7–68,4 MiB cada (18 workers, cerca de 1,15 GiB somados);
API variou de ~86 a 123 MiB; PostgreSQL de ~196 a 202 MiB; Grafana ~284 MiB de
384 MiB (74% do limite). CPU foi amostrada pontualmente, não existe média ou
pico contínuo confiável neste ensaio. A margem do limite do Grafana merece
monitoramento; o benchmark não causou aumento material perceptível no seu RSS.

**Persistência após o ciclo:** PostgreSQL 451.009.559 bytes; catálogo Bronze
165.270.000 bytes; 11.017.197 linhas armazenadas; pasta de artefatos 165.322.791
bytes em 19.592 arquivos. O volume de artefatos publicado pelos nove runs foi
8.278.461 bytes; as partições substituíram versões anteriores, portanto não se
deve somar esse número ao armazenamento total como crescimento líquido.

O espaço livre no C: foi medido em ~38,45 GB depois do ensaio. Uma leitura
anterior registrava ~46,5 GB; essa diferença de ~8 GB não é explicada pelos
8,28 MB dos artefatos deste benchmark e não foi atribuída a uma causa
verificada. `docker system df` mostrou 4,323 GB em imagens, 1,498 GB em volumes
e 371 MB de build cache no momento da verificação. Não foi feita limpeza
automática; investigar a tendência do disco antes de dimensionar ou iniciar
outro ciclo.

Esses tempos são wall-clock por run, incluem espera na fila e execução das
partições e não são uma comparação controlada com execuções históricas. A
amostra única não garante throughput futuro nem equivalência com o servidor.

## Mudanças verificadas nesta etapa

- Persistência transacional de tarefa por partição e run pai.
- Distribuição alternada das datas entre as pontas do intervalo.
- Leases, heartbeat, retomada de tarefas expiradas, retries e progresso
  agregado monotônico.
- Publicação de artefatos isolada por tarefa e proteção da partição válida
  anterior em falhas.
- Migration `0017` aditiva e guardada contra atualização com runs ativos.
- Escala local de 18 workers; scheduler continua desligado.
- Documentação reorganizada para descrever o runtime atual; propostas/MER
  preliminares e revisão de relações do Nexus legado removidos.
- Arquivos do antigo layout plano de `backend/app/` e testes correspondentes
  foram removidos quando substituídos pelos módulos organizados em
  `backend/app/modules/` e `backend/tests/modules/`. O código antigo fora de
  `nexus2/` não foi tocado.
- `.env.example` não contém mais uma senha Grafana hardcoded; use um valor
  local fora do repositório.

## Validação de código

| Verificação | Resultado |
|---|---|
| Backend `pytest` | 89 passaram; 2 testes de integração PostgreSQL ignorados por não haver `NEXUS2_TEST_DATABASE_URL`. |
| Ruff nos arquivos backend alterados | Passou após corrigir o import de `timedelta` detectado pelos testes. |
| `docker compose ... config --quiet` | Passou. |
| Health/API, migration e escala | API saudável, revisão 0017 e 18 workers confirmados após rebuild. |
| Frontend lint/build | `npm run lint` e `npm run build` passaram; TypeScript e Vite sem erros. |

## Escopo implementado e lacunas

- Bronze e fila: disponíveis para os 16 relatórios do catálogo.
- Silver: 152, 150, 629, 624 e 625.
- Planejamento: fluxo anual inicial de portfólio, forecast de volume e
  orçamento em rascunho.
- Sem Silver para 589, 590, 592, 595, 596, 617 e 619; sem Gold integrado,
  star schema geral, IAM, acesso usuário a usuário, hierarquia ou MCP.
- Não há rollout para servidor, nem configuração de produção validada.

## Próximos gates

1. Para a próxima otimização, considerar prioridade para datas de fechamento
   de mês ou datas historicamente pesadas, mantendo a ordem alternada como
   fallback; validar numa repetição controlada antes de mudar a política.
2. Não aumentar workers automaticamente: as três respostas mais pesadas do 619
   levaram 235–294s cada e já se sobrepuseram. Mais workers só ajudam se a fila
   for o gargalo e a Gobi tolerar a concorrência adicional; não aceleram uma
   requisição individual.
3. Investigar a diferença de espaço livre local antes de outro benchmark; não
   remover imagens, volumes ou artefatos sem identificar uso e obter aprovação.
4. Revisar o resultado local e obter aprovação antes de planejar aplicação no
   servidor; repetir migrations, observabilidade e benchmark com backup e
   verificação próprios daquele ambiente.
