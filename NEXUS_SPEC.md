# Blueprint Nexus · Bronze e Silver · 20/12/2026
Escopo desktop conforme PRODUCT.md e DESIGN.md v3. Ingestão Gobi, observabilidade e Silver técnica dos 17 relatórios. FORJA é independente. Planejamento fica para outro ciclo.

- America/Sao_Paulo. Primeira carga desde 01/01/2021 até a data de início inclusive. Após encerrá-la, esperar 30 minutos. Depois, iniciar a cada 30 minutos contados do início da atualização anterior. Se exceder o intervalo, executar uma atualização assim que liberar a fila, recalculando a janela atual. Sem sobreposição. O primeiro ciclo a partir das 03h de Brasília em cada data amplia o período para o primeiro dia dos 12 meses anteriores até hoje. Aos domingos o mesmo ciclo consulta desde 01/01/2021. A revisão maior inclui o período menor e uma consulta de cada snapshot. A chave de controle é a data local registrada na execução diária ou semanal. Sem seleção por pendências ou reextração inteligente.
- 150, 589, 590, 592, 595, 596, 617 e 629 por dia. Reprocessar desde o primeiro dia dos três meses anteriores até hoje inclusive. 619 com início e fim no último dia de cada mês já alcançado, sem datas futuras. 630 por competência com ambas as datas no dia 01. Em 19/12/2026 são 17.582 tarefas iniciais e 894 a cada atualização desde 01/09.
- 152, 188, 611 e 614 substituem o snapshot atual. 591, 624 e 625 substituem a captura do mesmo dia de conclusão e preservam a última válida de cada dia. Uma consulta sem datas por snapshot por execução. Não há retroatividade para snapshots nem garantia de captura em dias sem ciclo concluído para o relatório.
- Até 27 workers compartilhados. O primeiro lote inclui os 17 relatórios. Intercalar as competências do 630 com os diários em três faixas de tamanho semelhante. As duas primeiras avançam e a última retrocede. Os workers livres pegam a próxima tarefa sem esperar a faixa mais lenta. Cada arquivo é validado antes da troca transacional do caminho por relatório e período. Falhas preservam o arquivo anterior. Uma lista JSON válida vazia substitui imediatamente a partição correspondente, inclusive para snapshots. Sem consulta de confirmação. Sem deduplicação interna da resposta bruta.
- Até cinco tentativas. HTTP 429 reduz capacidade. Erros de autorização e falhas em massa pausam a fila. Pausar permite concluir requisições em andamento. Repetir falhas atua na execução mais recente. Uma execução pode encerrar com falhas. Verificar falhas antes do próximo ciclo, especialmente para datas fora da janela. O histórico operacional de tentativas cresce continuamente.

## Concorrência adaptativa
O serviço dispatcher reordena apenas tarefas disponíveis, sem acesso à Gobi. A cada 750 ms durante a carga, considera a ocupação por relatório e a mediana das últimas 30 durações de cada grupo entre as 600 tarefas concluídas mais recentemente na execução. Prioriza grupos sem atendimento. O peso cresce com a raiz quadrada da duração relativa a 5 segundos, entre 1 e 3. Os fechamentos do 619 competem separadamente dos demais dias. A partir de seis fechamentos ou duas competências do 630 simultâneas, outras filas têm preferência. São limites flexíveis para aproveitar capacidade livre. O worker continua processando se o dispatcher parar.

A ordem original dentro de cada grupo permanece disponível em base_order. Retries aguardam available. Não há garantia de um worker fixo por relatório. Tarefas antigas do 619 de dias comuns sem dados ficaram como skipped, fora dos totais. Os arquivos anteriores foram preservados. A avaliação de desempenho deve comparar janelas com mistura semelhante de relatórios e fechamentos.

## Agenda independente
O interruptor Agenda ativa controla apenas os próximos disparos. Desligar limpa next_run no PostgreSQL e preserva a carga ativa. Reativar durante a carga histórica mantém o primeiro disparo 30 minutos após o encerramento. Nos demais casos com histórico concluído aguarda 30 minutos desde a reativação, sem recuperar horários perdidos. Pausar carga impede novas tarefas e permite concluir downloads já iniciados. Retomar respeita o estado da agenda.

Verificação no Edge com teclado, recarga e reativação durante a carga real. Axe e Impeccable sem achados. Teste em tabelas temporárias confirmou a ausência de disparo ao encerrar a carga inicial com a agenda desligada, reativação e continuidade do ciclo ativo.

## Controle e qualidade
A cada minuto de execução, comparar a mediana dos oito diários com os dois minutos anteriores. Com 15 ou mais amostras e aumento acima de 50% ou falhas em pelo menos 5%, reduzir três posições. Recuperar duas por vez sem erros e com aumento de até 15% ou amostragem insuficiente. Respeitar espera de 60 segundos após cooldown e limite de 27. HTTP 429 mantém redução imediata.
Comparar por partição. Uma lista vazia válida gera zero linhas e não sinaliza anomalia. Corpo ausente, erro HTTP ou conteúdo inválido preservam a versão anterior. Para listas não vazias, queda superior a 50% ou mudança no conjunto de colunas gera aviso e permite gravação. Colunas são registradas a partir desta versão. O aviso da execução aparece agregado por relatório.
O painel detalha worker, relatório, período e duração. Previsão aproximada com médias das últimas três execuções, tempo em curso e concorrência por grupo. Não prevê pausas, falhas ou mudanças de capacidade.

## Auditoria de extrações
O serviço audit lê metadados e o volume Bronze somente para leitura. Após cada ciclo encerrado, compara o plano com a fila, sucessos, tentativas, partições, tamanho e presença dos arquivos. Distingue reconsulta, nova chave diária e substituição da mesma chave. Exclui tarefas skipped do plano e mantém as respectivas partições no inventário físico. Não deduplica linhas internas do fornecedor.

Relatórios locais em data/auditoria/ciclo-ID.json. O resumo.json consolida as três atualizações mais recentes após a terceira. Verificar anomalias, comparacao_completa e menor_folga_segundos antes de avaliar capacidade. Se outro ciclo começar antes da leitura consistente, a comparação pode ficar incompleta. O arquivo estado.json guarda o mapa de caminhos para a próxima comparação. Não publicar esses arquivos.

O replay de 12, 18, 21, 24 e 27 workers usa a ordem de início e a duração observada de cada tarefa concluída. Não reproduz efeitos de concorrência na API, espera por retries ou limites por grupo. Serve para selecionar capacidades candidatas a medições reais. A coleta não muda a agenda nem o teto de concorrência.

## Reutilização e painel
Calcular SHA-256 dos bytes do JSON recebido antes do gzip. Comparar apenas na mesma chave de partição. Um resultado idêntico preserva o arquivo original e atualiza tarefa, captura e contadores. Uma data nova dos snapshots diários gera outra chave mesmo com conteúdo idêntico. Mudanças de ordem ou espaços no JSON mudam o hash. Cada carga completa consulta novamente toda a origem. Até 64 KiB de JSON por worker ficam em memória antes da comparação. Acima disso a resposta é compactada em fluxo no disco. Havendo coincidência de hash e arquivo de tamanho esperado, reutilizar a contagem previamente validada e evitar nova leitura e análise do JSON. Para inicializar hashes antigos, executar docker compose exec -T api python backfill.py. O worker também calcula sob demanda.
O inventário registra linhas, bytes, variações entre ciclos e reutilizações válidas. O painel usa nexus_reused e nexus_saved como medidas de reuso, sem atribuir esse volume a espaço liberado. Medição sob demanda separa dados ativos, download, banco, auditoria e possíveis órfãos com mais de 60 segundos. O disco virtual Docker e os logs externos têm custos separados.
Na revisão visual v2, 14 testes passaram. Impeccable e axe sem achados no desktop, em detalhes, workers, armazenamento, filtro vazio em janela estreita e erro de conexão. Conferidos Tab, Enter, Escape e movimento reduzido. Em tabelas temporárias e diretório isolado, dois gzip com o mesmo JSON preservaram o caminho e uma mudança de bytes substituiu o arquivo.

## Silver 150 · Pedidos e vendas
Uma linha por registro recebido. Códigos e identificadores continuam textuais com remoção de espaços externos. Datas de pedido e entrega usam DATE. Entrega em branco vira NULL. Referência é a data da partição e deve coincidir com a data do pedido. As onze quantidades e valores usam DECIMAL(22,4). Formatos inválidos interrompem a publicação do mês. Nenhuma regra de deduplicação por ID ou interpretação de status comercial foi aplicada.

DuckDB com uma thread e 180 MB de memória configurada no motor, contêiner limitado a 512 MiB e uma CPU. Parquet Zstandard por mês, assinatura de versão e hashes diários no metadado. Ao alterar a transformação, incrementar VERSION. A data sem registros também participa da assinatura. Atualizar mês via arquivo temporário, reconciliação de linhas diárias, nova leitura das assinaturas e troca atômica. Conservar o mês anterior em caso de falha. A consistência entre meses é eventual. A Silver não chama a Gobi nem recebe seu token.

Primeira validação real em 20/12/2026 cobriu 2.179 datas, 72 meses e 653.256 registros. Contagens e somas por dia sem divergências. Seis entregas ausentes. Há 653.222 IDs distintos, incluindo 34 pares repetidos, um deles idêntico após normalização. A chave de negócio ainda precisa ser definida antes de qualquer exclusão.

## Catálogo e regras de associação
Em 20/12/2026 foram mapeados 17 relatórios e 270 campos. Consultar DICIONARIO.md e RELACIONAMENTOS.md. O perfil mais recente do 150 encontrou 33 IDs repetidos, todos com alteração de status, após atualização da Bronze. Preservar todas as ocorrências do 150, inclusive pedidos, IDs e linhas repetidos. Validar o 630 antes de calcular metas.

## Visão vendas_150 e cadastros
O catálogo /silver/nexus.duckdb referencia os Parquets do 150. A operação 51 marca bonificacao sem zerar valores e quantidades. A coluna canal_especial usa a regional cadastral do 188 para identificar EIC (doações) e FIFEIRO (produtos próximos do vencimento vendidos com desconto). Manter os campos originais somente nos arquivos de origem e nos Parquets de auditoria. Não converter códigos de produto. Não recalcular preços. Esses indicadores podem coexistir.

Junções à esquerda com clientes (611) e hierarquia (188) por cliente e loja e produtos (152) por código. Na visão de consumo o 150 fornece fatos, identificadores de transação e apenas as chaves cliente, loja e produto para os cadastros. Razão social, documento e segmento vêm do 611. Atributos comerciais e geográficos, inclusive canal, regional, modalidade, gerente, coordenador e executivo, vêm do 188. A visão hierarquia_comercial traduz supervisor para coordenador e vendedor para executivo. Se o supervisor não tiver código nem nome, o gerente assume a coordenação. O campo coordenador_assumido_pelo_gerente identifica essa situação. Sem gerente, seus campos ficam nulos. Se ambos estiverem ausentes, o coordenador também fica nulo. Dados parciais de uma pessoa nunca são completados pelos de outra. Descrição e atributos de produto vêm do 152. As chaves preservam zeros iniciais. Sem correspondência, manter a venda e atributos ausentes, sem preencher a partir do 150. Alterações no cadastro são refletidas em todos os períodos. Cadastro de fornecedores (614) disponível separadamente. Para produtos com código repetido após aparar espaços, selecionar a linha inteira de maior posição no array JSON. Os clientes, hierarquia e fornecedores precisam ser únicos por código e loja para publicar o catálogo. Em conflito manter a última versão válida. Renovar o catálogo quando mudar o hash de algum cadastro ou sua versão de transformação.

Validação de 20/12/2026 com 653.256 linhas e 11 somas diárias preservadas, 20.019 bonificações, 9.154 registros EIC e 728 FIFEIRO. Nenhum pedido sem cadastro. Conferidas as últimas posições dos 13.861 códigos no JSON do 152.

## Segunda carga histórica
A primeira terminou em 8.018,9 segundos com 17.582 tarefas válidas e 12.179.386 linhas. Inventário de 255.096.589 bytes incluindo 1.532 partições vazias antigas. A segunda carga manual usa o mesmo período e preserva o estado da agenda. Comparar os JSONs de auditoria dos dois ciclos, inclusive tentativas extras e variações de linhas e bytes. O tempo inicial inclui mudanças de código e intervenções. Não atribuir toda a diferença a uma otimização isolada.

Antecipar os fechamentos mais demorados do 619 usando o tempo da carga anterior. Após atender os grupos sem workers, priorizar até seis fechamentos em 27 vagas, proporcionalmente à capacidade. Repor vagas ao terminar uma tarefa, manter conexões HTTP e compartilhar três conexões de transação do worker. A conexão de coordenação é separada. Aplicar schema.sql uma vez por versão e repetir a reserva da fila após conflito transitório no PostgreSQL.

## Verificação das revisões
20 testes passaram. Em tabelas temporárias do PostgreSQL, comprovados os ciclos diário, semanal e retorno à janela curta, além da substituição por [] nos relatórios 150, 152 e 624. Impeccable e axe sem achados em desktop, workers, armazenamento, busca vazia em janela estreita com movimento reduzido e erro. Explicação da agenda aberta pelo teclado.

## Verificação
Testes de calendário, contagem, unicidade, parâmetros do 630 e virada do dia. Agendador verificado com tabelas temporárias no PostgreSQL. Edge desktop e janela estreita com movimento reduzido, navegação por Tab, estado vazio por filtro, carregamento, erro de conexão e sucesso com dados reais. Axe sem violações nos estados desktop, vazio estreito e erro. Impeccable detect sem achados. Revalidação com 27 workers em 19/12/2026 sem achados no Impeccable e no axe. Testados intervalos de 1 a 99 dias e distribuição inicial dos 17 relatórios. A duração do ciclo real depende da Gobi. Na revisão mensal do 619 passaram dez testes, incluindo ano bissexto e validação de listas vazias. Controle verificado em tabelas temporárias com transição 27 → 24 → 26 → 27. Painel de workers aberto pelo teclado, axe e Impeccable sem achados.

## Silver técnica e exploração das 17 fontes
O serviço silver-reports verifica mudanças a cada 300 segundos após o ciclo. Processa 589, 590, 591, 592, 595, 596, 617, 619, 624, 625, 629 e 630. Publicação mensal atômica em Parquet Zstd com verificação da origem e contagens diárias. Preservar repetições, inclusive no 630. Usar DATE com indicação de inválidos e DECIMAL(32,10) nos campos numéricos definidos. O catálogo de vendas e cadastros continua a cargo de silver.

O explorador consulta as camadas em modo de leitura por referência, com paginação, busca e ordenação. O mapa mede cobertura de chaves. Vínculos do 592 com clientes e fornecedores permanecem hipóteses. A Gold financeira está em prévia para validação.

Na conferência local de 20/12/2026, as 34 consultas de relatório e camada funcionaram. Bronze com 12.179.386 linhas e Silver com 12.179.375, diferença de 11 pelo último código de produto no 152. Nas 12 fontes adicionais, check_reports.py encontrou zero divergências de contagem e somas por data. 20 testes unitários passaram e Ruff sem ocorrências. Impeccable sem achados e axe sem violações detectadas no Edge em início, mapa, qualidade, exploração, vazio, largura reduzida e erro. Verificados teclado e redução de movimento.

## Relações em Engenharia de dados
Grafo com 17 nós e 24 vínculos medidos. As quatro hipóteses financeiras adicionais seguem os percursos do PMR (592 → 596 → 595) e PMP (592 → 590 → 589). Comparar filial, documento normalizado, prefixo, parcela, tipo, cliente ou fornecedor e loja para títulos. Nas notas usar filial, documento, série, contraparte e loja. Excluir chaves incompletas da correspondência. Contar linhas de origem com uma ou várias correspondências sem multiplicar valores. O denominador é a origem inteira, sem filtrar o tipo de baixa. A normalização de documento encontrou 20 movimentos com múltiplos títulos a receber e 9 com múltiplos títulos a pagar. Não autorizar cálculo de prazos sem validar critérios e granularidade.

Lista técnica 591 por filial na última referência. Percorrer g1_cod → g1_comp sem limite fixo, aceitar subestruturas compartilhadas, sinalizar ciclos e suspender a profundidade se houver ciclo. O grafo resume relações entre relatórios. A estrutura original com quantidades e perdas permanece intacta. Testes com componentes compartilhados, filiais, ciclo e 1.500 ligações passaram na suíte de 23 testes.

## Exportação do explorador
POST /api/engineering/excel recebe os mesmos parâmetros da página, ignora paginação e preserva filtros e ordenação da referência selecionada. Leitura em lotes de 500, arquivo temporário removido após resposta e nova aba ao atingir o limite do Excel. Desativar interpretação de textos como fórmulas ou links. Usar o dicionário para datas e decimais da Bronze, e os tipos nativos da Silver. Na verificação do 150, 133 linhas em seis páginas resultaram em 133 linhas de dados nas duas planilhas, com 1.463 células decimais em cada uma.

## Visão geral e qualidade por fonte
Exibir volumes em linhas e MiB separadamente, informação da última consulta e estado da carga. Não somar as duas camadas como dados únicos. A tela de qualidade compara as contagens de todas as fontes, indica diferenças e mostra o número de relações e hipóteses por tabela. O indicador de datas inválidas considera somente fontes com verificação disponível. Contagem igual não garante conteúdo igual. As regras específicas do 150 ficam em uma seção expansível.

## Intervalos de referência
Em Extrações, filtrar os volumes da Bronze e a última coleta por referências disponíveis entre os limites inclusivos. Estado, tarefas e reutilização permanecem relativos ao ciclo. Excluir partições ignoradas e cadastros somente atuais. No Explorador o intervalo substitui a referência única e se aplica à paginação, comparação e Excel. O 630 usa o primeiro dia do mês e o 619 usa o fechamento. Nenhuma consulta dispara extrações. Verificação de 29/11 a 02/12/2026 no 150 com 1.405 linhas em ambas as camadas e na planilha da Silver.

## Acompanhamento de carga e mês padrão
A visão geral consulta /api/status a cada cinco segundos com a aba visível. A espessura representa o volume na consulta inicial ou atualização manual. O progresso e os workers são atualizados separadamente. Pulsos indicam trabalho ativo, sem estimar vazão. A seleção exibe o relatório, tarefas e workers.

O Explorador oferece somente intervalo para dados temporais. Limitar o padrão ao último ciclo encerrado disponível na visão geral. Usar o mês da última referência disponível até esse limite, com o primeiro dia como início. Sem ciclo anterior, usar a última referência disponível. Cadastros atuais dispensam datas. Em 20/12/2026 o teste no Edge confirmou 01/12 a 19/12 no 150 e 27 workers distribuídos em 10 fontes durante a revisão. Axe e Impeccable sem ocorrências nas verificações realizadas.

## Auditoria inicial da Silver de negócio em 20/12/2026
Conferidas as contagens das 17 fontes. A única diferença foi a retenção do último produto por código no 152 (11 linhas). No 624 de 20/12 a Bronze e a Silver têm 2.403 empenhos zerados de 2.557 e soma 19.412,3445. A API usa representação decimal fixa na consulta e preserva a precisão sem conversão para float.

Entre os 18 vínculos não classificados como hipóteses, oito apresentaram linhas sem correspondência. No cadastro de produtos, 591 teve 8 ocorrências de pais sem cadastro (4 códigos), 625 teve 86, 619 teve 12.500 (18 com chave vazia), 630 teve 39 e 589 teve 5. O 589 teve ainda 37.614 linhas sem fornecedor e loja correspondentes, o 595 teve 10.442 sem cliente e loja e o 596 teve uma. Os três vínculos do 150 tiveram cobertura completa. Avaliar cadastros históricos antes de classificar ausências como erro.

No 630 de dezembro, 7.672 linhas são repetições exatas além da primeira ocorrência, incluindo 3.862 com meta não zerada em caixas ou reais. Em novembro, 6.229 e 3.972 respectivamente. As quantidades se repetem na Bronze e na Silver. Preservar todas até validação comercial da granularidade.

## Decisões comerciais e financeiras de 20/12/2026
Preservar integralmente o 630. Comparadas com aritmética decimal na Bronze e na Silver, as somas de zmt_metars de novembro e dezembro de 2026 conferem até o centavo com as referências comerciais fornecidas. A validação é mensal e não estabelece unicidade por cliente. Conferir ZMT_CNPJ na Silver por competência e validar contagens e somas. Manter ausências históricas sem imputação. Não inferir loja ou cliente automaticamente.

Títulos e notas fiscais são opcionais para o conjunto das movimentações bancárias. Preservar o 592 integralmente. Separar cobertura de chaves, elegibilidade dos indicadores e integridade. Ver RELACIONAMENTOS.md.

## Financeiro · auditoria prévia à Gold
O script backend/finance_audit.py lê os Parquets dos relatórios 592, 596, 590, 595 e 589 e gera um arquivo local de revisão. Não publica indicadores. A chave de movimento para título considera filial, documento normalizado, prefixo, contraparte, loja, tipo e parcela. Em recebimentos usa e5_cliente e em pagamentos e5_clifor. Parcela vazia significa parcela única. O grafo e a auditoria aceitam vazio com vazio e exigem as demais partes da chave.

Agrupar títulos antes de cruzar com movimentos e identificar chaves com múltiplos candidatos. Agrupar itens de nota por filial, documento, série, contraparte e loja. Divergências de emissão ou total do cabeçalho impedem a atribuição automática da data da nota. Várias linhas não demonstram várias notas. Verificar a igualdade de linhas e soma dos movimentos antes e depois do cruzamento. O valor bruto registrado não equivale a caixa líquido.

O diagnóstico de estorno usa os marcadores ES e E2 do original com filial, prefixo, número, parcela, tipo, contraparte, loja e sequência. Não excluir automaticamente lançamentos da mesma chave. Confirmar com a origem o sentido do movimento, a identidade de cada baixa, o vínculo de estorno e quais liquidações têm efeito caixa. As datas iniciais dos prazos aguardam validação.

## Liquidação e escopo operacional
Para operações usuais de compra, verificar SE2 (590) com SF1/SD1 (589) e fornecedor/loja no 614. Para vendas, verificar SE1 (596) com SF2/SD2 (595) e cliente/loja no 611. A direção vem do título. Conferir créditos, devoluções e estornos separadamente. O cadastro e a nota reforçam o vínculo sem garantir efeito de caixa.

A compensação reduz o saldo do título uma única vez. Excluir seu valor do numerador e do denominador do PMR. Ao detalhar um título, mostrar as compensações, datas e valores separados do caixa e do valor que ponderou o prazo. Preservar os lançamentos de origem e exigir evidência para parear CP e BA. Não incluir o mesmo abatimento duas vezes.

O PMP operacional considera apenas PA, ME, MP, EM, PP e SI no campo d1_tp. Aplicar a mesma lista de seis tipos às faturas FT, verificando os itens SD1 das notas de origem. Exigir vínculo comprovado entre fatura, títulos originais e notas. Coincidências de fornecedor, data ou valor são pistas e não autorizam inclusão. Classificar a nota antes da associação aos pagamentos. Em notas mistas selecionar exclusivamente os itens desses tipos, sem rateio. Manter os valores dos itens em granularidade própria. Uma baixa sem atribuição confiável aos itens operacionais deve permanecer em revisão. Sem nota não há comprovação do tipo de item. Os totais da auditoria são movimentos candidatos anteriores à aplicação dos critérios de estorno e liquidação.

### Triagem de baixas
VL e BL são candidatos de caixa. Na auditoria, CP e motivo CMP ficam no detalhe, BA, V2, JR, MT e DC não recebem peso independente. Os juros e as multas incorporados ao valor da baixa já participam do PMP. ES e E2 são estornos e ficam fora dos indicadores. E2 refere-se a cobrança descontada. Um lançamento original comprovadamente estornado também não deve compor a Gold. Não presumir que toda baixa da mesma nota foi estornada. A identificação do original permanece em validação. Os demais códigos exigem análise. Compensações ficam exclusivamente no detalhe tanto do PMR quanto do PMP.

A planilha local separa Critérios, Estornos por origem, Itens de notas mistas (todos os itens elegíveis da fonte) e Baixas de notas mistas (movimentos ligados a títulos únicos). As abas de diagnóstico não publicam prazos. Fonte de referência para tipos de documento [TOTVS, E5_TIPODOC](https://centraldeatendimento.totvs.com/hc/pt-br/articles/360022538171).

## Gold financeira · primeira prévia
O serviço gold verifica os arquivos da Silver a cada 300 segundos e reconstrói o Parquet quando necessário. Confere contagem, unicidade por movimento da publicação e soma dos valores antes da troca atômica. A API lê o arquivo em modo somente leitura. A Gold preserva movimentos não classificados para conciliação. O painel filtra vínculos exclusivos com título único e permite navegar por mês, contraparte, loja e histórico do título.

No PMR, o valor recebido na data da baixa VL ou BL é a referência definitiva, sem dependência de extrato externo. Exigir emissão fiscal, prazo não negativo e valor positivo. Excluir CP e motivo CMP dos prazos de caixa e preservar no detalhe. Títulos com V2, ES ou E2 na mesma chave normalizada ficam em revisão até identificar a entrada efetiva ou o par estornado. Estornos nunca recebem peso.

O tipo do produto vem do 152 pelos itens do 595. Basta um item correspondente para incluir a nota inteira uma vez por movimento. Descrições locais são editáveis neste navegador. O histórico identifica lançamentos fora do período ou dos filtros. Evidenciar o desconto informado na baixa sem deduzi-lo. A diferença aritmética entre o título, baixas, compensações e descontos DC não comprova saldo em aberto.

No PMR, ponderar dias corridos entre emissão do título e movimento pelos valores elegíveis. Excluir antecipações para revisão. No PMP os itens de notas mistas estão separados na auditoria sem rateio e os pagamentos sem alocação permanecem pendentes. Não somar toda a nota nem atribuir o mesmo item a várias parcelas.

## PMR analítico
A referência funcional é FinanceiroArena.tsx do Nexus original. Manter as exclusões da nova Gold para os três prazos. Para cada baixa incluída, usar como peso o valor recebido e como início a emissão do título SE1 (E1_EMISSAO). A emissão fiscal permanece obrigatória para validar a nota, sem substituir uma data de título ausente. Os finais são respectivamente a data de caixa, o vencimento real e o vencimento original. Na ausência da data, excluir o peso só daquela métrica. Atraso em dias corridos é movimento menos vencimento real. Não ocultar antecipações no detalhe.

Agrupar pela razão social atual do 611, preservando códigos e lojas nos documentos. Consolidar status do 188 por CNPJ, com prioridade para inativo conforme referência original. Filtros múltiplos combinam alternativas da mesma dimensão e interseção entre dimensões. Exibir parcelas e baixas inclusive as desconsideradas. A aba de histórico abre o título inteiro fora dos limites do filtro e busca os itens no 595 por filial, série, NF, cliente, loja e emissão. Descrição pelo 152. Unitário calculado por d2_total dividido por d2_quant, sem divisão por zero. Valores de nota e título podem repetir por movimento. Não somar essas colunas. A exportação lista todos os movimentos filtrados e separa o peso elegível.

Verificações locais em 20/12/2026. Ponderação reconciliada nos três prazos entre junho e novembro. Soma dos gráficos por mês e regional igual ao total. Arquivo de novembro com duas regionais conferido por quantidade de linhas e soma dos pesos.

### Base fiscal do PMR

Como no Nexus original, o vínculo SE5 → SE1 → SF2 é obrigatório antes de oferecer busca, opções, ranking, histórico e Excel. Exigir movimento positivo datado e NF de saída identificada com emissão válida. Preservar na Gold o movimento sem vínculo fiscal para auditoria. Não transferir automaticamente ao PMP nem bloquear por nome ou série. O prazo realizado usa o valor de cada movimento elegível e os dias desde a emissão do título até a baixa SE5 (E5_DATA). Preservar as regras de caixa e revisão definidas acima.

### PMR único

O painel usa exclusivamente recebimentos VL e BL elegíveis na data do movimento. Busca de clientes, ranking, linhas por cliente e Excel exigem entrada no período. Preservar a trilha completa do título no detalhe, incluindo descontos e compensações sem peso no PMR. Manter a revisão conservadora por título para ES, E2 e V2 até validar o pareamento. A API rejeita parâmetros de cenário e de seleção de tipos para o peso. A Gold define uma única elegibilidade. Dividir a soma dos produtos de cada valor recebido pelos dias entre E1_EMISSAO e E5_DATA pela soma dos valores recebidos. Não deduzir DC novamente, somar compensações ao caixa ou repetir baixa por item. Prazos de vencimento são referências contratuais. O gráfico deve distribuir os meses pelo espaço disponível.

### Dossiê do cliente

O cliente abre os movimentos do recorte agrupados por tipo da SE5, motivo de baixa, espécie e inclusão no PMR. O valor lançado é informativo. Somente pesos elegíveis compõem o total recebido e a média. Manter o ranking e o Excel restritos aos recebimentos. Associar pendências pelo código e loja do cliente na SE5, sem inferir título, nota ou peso. Excluir a rota exclusiva de pagamentos. Abrir grupos sob demanda e mostrar o histórico do título além do período quando existir vínculo único.

O gráfico mensal ocupa a largura disponível abaixo dos indicadores. Representar meses sem recebimento com lacunas, sem interpolar ou atribuir zero. A seguir vêm as regionais e o detalhamento. O filtro de regionais permite múltiplas escolhas e vale para consulta, dossiê e Excel. O efeito no PMR usa apenas Entra ou Fora, com justificativa acessível por mouse e teclado. Identificar separadamente títulos ausentes e ambíguos. Não exibir estimativa de capital de giro.

Painel Financeiro agrupa as páginas PMR e PMP em rotas independentes. A rota anterior abre o PMR. Conceito expande na página e explica a fórmula, as referências, exclusões e diferenças históricas. O gráfico mensal apresenta barras de caixa recebido em reais e linhas em dias para PMR, vencimento real e prazo contratual. A legenda controla a visibilidade sem alterar o cálculo. Omitir contadores técnicos e horário de publicação do resumo executivo.

### PMP operacional no Painel Financeiro

O PMP usa o período da saída efetiva de caixa da SE5, a parcela a pagar na SE2 e a emissão da nota de entrada da SF1. O prazo médio é a soma de cada valor pago multiplicado pelos dias desde a emissão da nota até a baixa, dividida pelo total pago elegível. Os prazos contratual e real usam os vencimentos da SE2 com a mesma origem e ponderação. O PMR mantém a emissão do título como origem. Arredondar apenas para exibição em dias inteiros.

Filtrar e comparar as combinações distintas de tipos SD1 por nota, classificando cada pagamento uma única vez. Uma nota com mais de um tipo operacional pertence à sua combinação. Não ratear notas com itens não operacionais. Manter em revisão pagamentos sem atribuição operacional segura. A razão social e o CNPJ do fornecedor vêm do cadastro 614. Abrir no dossiê grupos por tipo, motivo e espécie, seguidos do histórico do título e dos itens da compra. Somente saídas elegíveis têm peso no painel e no Excel. Conferir totais, prazos, dossiê, itens e arquivo em check_finance.py.

### Transferências internas e classificação de serviços

Excluir do PMR e do PMP todas as lojas do código interno 000001 da Linea, tanto no cadastro de clientes quanto no de fornecedores. Preservar o lançamento na Gold com o motivo de transferência interna para auditoria. Não usar coincidência textual de nome ou raiz de CNPJ. O tipo D1_TP SI é serviço de industrialização e integra o escopo operacional do PMP. Continuam valendo as regras de caixa, vínculo e notas mistas sem rateio.

Ao interpretar novos campos e siglas, consultar a documentação oficial do Protheus e conferir os valores configurados na empresa. Registrar a fonte e distinguir as definições locais das definições universais.

Na SE5 (592), exigir E5_BANCO preenchido após remover espaços e E5_RECPAG compatível com o título para toda baixa elegível. Recebimento R exige SE1 e pagamento P exige SE2. O banco sozinho não qualifica o movimento. Preservar as demais regras de caixa, estorno, vínculo fiscal, Linea e escopo operacional, inclusive em FT. Sem banco ou com direção divergente, manter o movimento na auditoria sem peso. Durante a migração, preservar a Gold publicada até que todo dia com movimentos tenha o novo leiaute.

Na meta 630, manter ZMT_CNPJ como texto e preservar todas as linhas. O CNPJ é dimensão de análise e não constitui chave única. Não inferir loja, remover duplicatas nem substituir CNPJ ausente.

## Publicação e baixas por banco

A visão geral conecta Bronze e Silver à Gold financeira publicada. Retirar a página Integridade e manter as verificações internas. A rota antiga retorna à visão geral. Extrações preserva o horário da Gold e compara seis execuções, incluindo a atual. GET /api/engineering/publication consulta metadados e histórico sem recalcular prazos.

Em PMR e PMP, a abertura Baixas por banco compara as baixas positivas VL e BL do período com banco preenchido e direção R ou P, respectivamente. O bruto inclui movimentos sujeitos à revisão por estorno. Não interpretar como saldo líquido ou total de todas as operações bancárias. Sem filtros, partir do livro completo, inclusive títulos sem vínculo e transferências internas. Com filtros, restringir ao recorte de títulos identificáveis disponível no painel. Conservar zeros à esquerda dos códigos bancários.

A parcela incluída usa a decisão da Gold. Exibir os motivos e valores fora do indicador por banco, incluindo FT sem nota confirmada. Preservar o detalhamento por cliente e fornecedor. Verificar no servidor a igualdade entre bruto e soma das parcelas, a soma dos motivos e a paridade com o painel, com e sem filtros.

## Auditoria de recebimentos da SE5

Executar backend/audit_pmr.py no ambiente da API com data inicial e final inclusivas (AAAA-MM-DD) e destino XLSX privado. O inventário cobre os dois sentidos do histórico publicado. A abertura seleciona R pela data do movimento, preservando títulos anteriores e itens em aba separada. Verificar a versão da Gold e as entradas da Silver, conciliar a SE5 por volume e soma, conferir SE1 e o vínculo com SF2, SD2 e cadastro de produtos. As somas de lançamentos no inventário não são saldos bancários.

No PMR, usar apenas entradas VL ou BL positivas em banco com R e vínculo comercial elegível. Pagamentos parciais contam individualmente. Estorno ES com direção P anula somente o movimento original se houver vínculo único nos dois sentidos, com mesma chave, sequência não vazia, valor positivo e data igual ou posterior. CP e BA exigem ambos sem banco. VL e BL exigem mesmo banco preenchido. Manter o título em revisão diante de ES sem correspondência segura, E2 ou V2. A regra do PMP permanece inalterada. Preservar as duas pontas do estorno no dossiê e retirar a compensação estornada da composição. A abertura bancária do PMR fica no dossiê do cliente.

## Proposta em avaliação · leitura do PMR

Separar o prazo realizado (emissão SE1 até entrada SE5) das duas referências de vencimento. Para as mesmas baixas e pesos, mostrar a contribuição do prazo até E1_VENCTO, da diferença entre E1_VENCREA e E1_VENCTO e do desvio entre entrada e E1_VENCREA. Não inferir renegociação, atraso contratual ou inadimplência apenas por divergência das datas. Confirmar com o financeiro como os vencimentos são mantidos antes de classificar pontualidade. Preservar a média ponderada sem arredondamentos intermediários.

## PMR · definições comerciais confirmadas

Considerar as entradas bancárias elegíveis de vendas de produtos. Na SF2 exigir tipo N em toda a nota. Em todos os itens da SD2, buscar o código no cadastro oficial 152 e exigir PA ou ME. Aceitar a combinação PA e ME. Notas com qualquer outro tipo, item sem cadastro ou natureza não confirmada permanecem fora por inteiro. Não ratear. Preservar os motivos na Gold, no dossiê e na auditoria. Calcular o peso uma vez por movimento, sem replicá-lo pelos itens. Manter o PMP independente dessa classificação.

A visão geral mostra linhas contínuas entre Bronze, Silver e Gold, sem valores financeiros. Fontes sem vínculo financeiro terminam na Silver. O Explorador lê a Gold publicada por data de movimento. Movimentos financeiros inclui ajustes e exclusões. PMR e PMP selecionam apenas lançamentos incluídos na respectiva rota. O intervalo inicial começa no primeiro dia do mês da última data disponível em cada conjunto. Usar os mesmos filtros de pesquisa e ordenação na tela e no Excel. Relações exibe o grafo completo, sem filtros de Gold. Selecionar nós e arestas para consultar a composição dos vínculos.

O PMR explica a conferência a partir do banco em Conceito. O gráfico mensal precede as regionais e o ranking. Foram removidas as distribuições por prazo e pontualidade e a contribuição regional. Preservar os prazos ponderados sem arredondamento até a apresentação.

### Comparativo do PMR

Logo abaixo de Conceito, apresentar a regra original reconstituída e a atual sobre a mesma publicação, com período, região e busca aplicados. Mostrar PMR, valor ponderador, composição por tipo e diferença atual menos original. Em dias, subtrair os números exibidos. Sem valor elegível, o prazo fica indisponível. Comparativo é apenas leitura. O indicador, o Excel, a visão geral e o dossiê continuam usando exclusivamente a regra vigente.

Referência local do Nexus original em ef7dde43, módulos gobi_client, pmr_engine, estornos e materialized. Vincular movimentos a títulos NF e à nota. Usar E5_VALOR menos E5_VLDESCO, somente se positivo. Contar dias desde F2_EMISSAO, limitados a zero quando negativos. Quando há ES ou E2 na chave e sequência, retirar os movimentos exceto VL. A referência não exige banco, direção R, classificação PA ou ME nem a exclusão da Linea. Não interpretar o valor de referência como caixa.

A Gold guarda peso_original e dias_original por movimento. Usar a data fiscal única disponível nas chaves normalizadas da Silver atual. A reconstituição não reproduz necessariamente o banco histórico, os cadastros ou as duplicidades da versão anterior. Publicar a Gold antes de atualizar a API. Conferir as somas por tipo nas duas versões e a igualdade entre o PMR atual da tabela e do painel com check_finance.py.

Os campos E1_VENCTO e E1_VENCREA podem ser alterados. Mostrar vencimento cadastrado e vencimento real como referências atuais. Não inferir prazo contratado original ou prorrogação. Para reconstruir o acordo original, é necessário um histórico de alterações ou outra fonte que registre o vencimento inicial.

Não há meta aprovada para 2027. Até aprovação, não atribuir faixas de desempenho ou cores de atingimento ao PMR.

## Revisão pendente do PMR · 22/12/2026

As definições anteriores de caixa e exclusão de compensações ficam registradas como a regra atualmente implementada, mas o conceito está em reavaliação. Não mudar elegibilidade, pesos ou indicadores até fechar a análise e confirmar a semântica financeira.

Limite observado na Silver atual: o relatório 596 tem E1_FILIAL, E1_PREFIXO, E1_NUM, E1_PARCELA, E1_TIPO, E1_CLIENTE, E1_LOJA, E1_VALOR, E1_EMISSAO, E1_VENCTO e E1_VENCREA. Não traz E1_SALDO nem E1_BAIXA. Assim, o Nexus consegue vincular movimentos e títulos, mas não mensura o saldo em aberto a partir da SE1 publicada. E1_SALDO precisa ser pedido na fonte Gobi e validado antes de qualquer visão de carteira aberta.

Separar três perguntas na análise: prazo realizado até o dinheiro creditado (SE5), tempo até a liquidação total incluindo abatimentos sem caixa (SE1/SE5), e exposição ainda aberta (saldo SE1 e idade do título). Compensação reduz o saldo a receber, mas não representa dinheiro entrado. E1_BAIXA registra a última data de baixa ou compensação e não substitui o histórico de cada movimento na SE5. Evitar somar saldo SE1 com baixa SE5 como se fossem a mesma medida.

A auditoria deverá comparar valores e prazos no mesmo conjunto de títulos, separando principal recebido, compensação, desconto, juros/multa, estornos e saldo remanescente. Para títulos em aberto, apresentar saldo e envelhecimento por emissão/vencimento, sem inserir uma data futura de pagamento na média realizada. Avaliar se o indicador executivo continua sendo prazo de caixa e se a carteira aberta aparece como análise complementar. Confirmar a regra de negócio com o Financeiro antes de promover cenários a indicadores oficiais.

## Correção de snapshots diários · 22/12/2026

591, 624 e 625 são consultas sem parâmetro de data. Um ciclo deve emitir uma solicitação por relatório; a chave da Bronze deriva do dia real da captura. Filas antigas podem conter tarefas associadas a datas históricas, mas essas datas não alteram a resposta da Gobi. Ao reiniciar o worker, marcar as tarefas pendentes desse formato como ignoradas e manter uma tarefa snapshot por relatório no ciclo ativo. A agenda permanece no estado controlado pelo operador; este reparo não a ativa.
