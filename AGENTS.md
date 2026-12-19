# Guia de contribuição do Nexus 2.0

## Escopo e estado

O projeto ativo fica em `nexus2/`. A arquitetura atual é um monólito modular
composto por API, workers, scheduler opcional e comandos de materialização. O
runtime local usa PostgreSQL e artefatos Bronze em `data/bronze`; o banco e os
artefatos locais contêm dados e não devem ser apagados ou tratados como base
vazia.

O servidor ainda não recebeu esta implementação. Não implante, migre nem
altere recursos do servidor sem aprovação explícita após o gate local.

## Limites dos módulos

```text
backend/app/
  api/v1/       contratos HTTP e serialização
  bootstrap/    composição de API, worker, scheduler e comandos
  core/         configuração, banco e telemetria
  modules/
    bronze/     fila, tarefas, Gobi, artefatos e catálogo
    silver/     materializadores e persistência por domínio
    planning/   portfólio anual, forecast e orçamento
    operations/ política de atualização agendada
```

- Regras de negócio pertencem ao módulo do domínio; mantenha API e bootstrap
  como adaptadores/composição.
- `app/models.py` registra as entidades SQLAlchemy usadas pelos repositories e
  Alembic.
- Bronze guarda os payloads fora do PostgreSQL e referencia arquivos por
  catálogo/linhagem; Silver e dados relacionais da importação da Padronização
  permanecem no PostgreSQL.
- Não crie fatos genéricos, chaves de negócio, deduplicação, relações de
  hierarquia, tabelas Gold ou MCP sem contratos e workflows aprovados.

## Invariantes de extração

1. A API grava o run pai e suas tarefas de partição atomicamente no PostgreSQL.
2. Um worker reivindica uma tarefa por lease e executa no máximo uma requisição
   Gobi por vez; a capacidade total configurada é 18 workers.
3. Datas temporais são enfileiradas alternando início/fim. Cada tarefa publica
   um artefato isolado; nunca misture staging de execuções ou leases distintos.
4. Progresso do run pai só avança após a publicação da partição. Falha não
   substitui dados Bronze válidos já referenciados.
5. Respostas Gobi, JSONL gzip, exportações e leituras Silver devem operar em
   streaming ou lotes limitados; não carregar o histórico inteiro em memória.
6. Preserve linhas repetidas, nulos e textos da origem. IDs de ingestão e hashes
   não são chaves de negócio.
7. Snapshots vazios/incompletos não removem a última captura válida. 624/625
   mantêm a última captura válida por data local; outros snapshots mantêm
   `current`.
8. Recuperação de tarefa expirada respeita lease/contagem de tentativas; uma
   publicação parcial nunca vira estado de sucesso.
9. Não registre nem revele tokens, senhas, conteúdo de `.env` ou credenciais de
   banco. Use `.env.example` apenas com placeholders.

## Banco e migrations

- Nunca edite migrations já aplicadas; crie uma nova revisão Alembic.
- A migration `0011` é destrutiva e sem downgrade; valide o ambiente antes de
  aplicar qualquer cadeia de migrations.
- `0017_durable_partition_tasks` cria a fila durável e se recusa a migrar se
  houver runs ativos. Aplique-a somente depois de verificar que a fila está
  drenada.
- O Compose executa `alembic upgrade head`; confirmar base, volume e revisão
  antes de `up`.
- Não remover volumes, tabelas, artefatos Bronze ou dados de usuário como
  estratégia genérica de troubleshooting.

## Desenvolvimento e testes

Backend:

```powershell
Push-Location .\backend
try { python -m pytest -q } finally { Pop-Location }
```

Frontend:

```powershell
Push-Location .\frontend
try { npm run lint; npm run build } finally { Pop-Location }
```

Testes PostgreSQL exigem `NEXUS2_TEST_DATABASE_URL` isolado. Mudanças de
backend/schema também devem validar os arquivos tocados com Ruff e a
configuração Compose. Mudanças de UI devem validar lint e build.

## Documentação de referência

- `README.md`: execução local e escopo entregue.
- `docs/architecture/overview.md`: topologia, pipeline, limites e observabilidade.
- `docs/data/current-contracts.md`: fontes, retenções e materializações atuais.
- `docs/system-map.md`: arquivos ativos e suas responsabilidades.
- `docs/project-status.md`: baseline local, gates e evidências verificadas.

Atualize somente documentação diretamente afetada. Registre resultados de
benchmark como medições observadas, com intervalo, concorrência, falhas e
limitações; não extrapole para produção.
