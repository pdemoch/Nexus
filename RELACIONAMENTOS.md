# Nexus · Relacionamentos para o planejamento anual

Leitura de 20/12/2026. Consulte as contagens por chave no [dicionário](DICIONARIO.md). A análise foi feita enquanto a segunda carga terminava, com leituras independentes por relatório. O inventário final da Bronze confirmou 12.179.386 linhas. Valores de negócio e registros individuais permanecem no ambiente local.

## Como associar pedidos

```mermaid
flowchart LR
    pedidos["150 · Pedidos e vendas"] -->|"cliente + loja"| clientes["611 · Clientes"]
    pedidos -->|"cliente + loja"| hierarquia["188 · Hierarquia atual"]
    hierarquia -->|"cod + loja"| clientes
    pedidos -->|"produto"| produtos["152 · Produtos"]
    metas["630 · Metas mensais"] -.->|"produto com exceções"| produtos
    entradas["589 · Notas de entrada"] -.->|"fornecedor + loja"| fornecedores["614 · Fornecedores"]
    saidas["595 · Notas de saída"] -.->|"cliente + loja"| clientes
```

As setas contínuas indicam cobertura completa sem multiplicação na amostra integral da origem indicada. As pontilhadas exigem tratamento de exceções. Não são restrições físicas de banco.

1. A visão vendas_150 associa 611 e 188. Cada um tem 54.475 combinações distintas de cliente e loja. Os dois cobrem as 653.256 linhas do 150. Preservar zeros iniciais, aparar espaços e verificar unicidade em cada atualização. Usar os cadastros atuais, inclusive para períodos passados. O 611 fornece razão social, documento e segmento. O 188 fornece localização, canal, regional, modalidade e os códigos e nomes de gerente, coordenador e executivo. Na ausência do supervisor, o gerente assume a coordenação. Se nenhum estiver cadastrado, os dois campos ficam vazios. A hierarquia atual não comprova a estrutura vigente no mês do pedido.
2. Obter a descrição e os demais atributos de produto exclusivamente da dimensão produtos do 152 com a última ocorrência na ordem do JSON por código aparado. O 150 teve cobertura completa, mas o 152 contém 11 pares de códigos repetidos após remoção de espaços. Foram observadas diferenças em descrição, tipo e unidade. A expansão de uma junção direta atingiria 501 linhas do 595, 9.037 do 617 e 5.914 do 619. O dicionário mede a ambiguidade antes da seleção. A visão conserva a venda mesmo sem correspondência.
3. Reconciliar a quantidade de linhas e as somas diárias das 11 medidas do 150 antes e depois das junções. Investigar diferenças antes de publicar indicadores.

## Decisão sobre o 150

- **150.** A leitura mais recente encontrou 33 IDs com dois registros cada. O status é a única diferença após normalização. Os 66 registros têm quantidade pedida, faturada ou valor faturado não nulo e diferente de zero em ao menos uma medida. ID e status foram únicos nessa leitura, mas status é mutável. Preservar todas as linhas e todos os status. A operação 51 marca bonificação. Não excluir doações ou vendas próximas do vencimento. Quantidades e valores permanecem como recebidos.

## Regras ainda abertas

- **630.** Em 1.158.460 registros, 440.937 ocorrências repetem todos os campos de outra linha na mesma competência, com igualdade numérica e textos originais. Em 43 competências há repetição. Das ocorrências excedentes, 172.115 apresentam meta em caixas ou reais diferente de zero. A chave comercial proposta também colide. O CNPJ ainda está ausente na origem. Preservar todas as ocorrências. A soma de zmt_metars sem deduplicação confere com os totais informados para novembro e dezembro de 2026 em ambas as camadas. A abertura por cliente permanece pendente até receber e validar o novo campo.
- **Planejado e realizado.** Após validar o 630, agregar cada fonte separadamente na dimensão comum confirmada. Evitar associar uma meta mensal diretamente a cada item do pedido. Confirmar se o realizado usa data do pedido ou emissão da nota. O 150 não traz data de faturamento explícita.
- **589 e 595.** Valores brutos de cabeçalhos podem se repetir por item. Validar a identidade documental e tratar devoluções antes de usar totais. O 595 ainda apresenta 336 excedentes na combinação testada.
- **590 e 596.** Ao preservar vazios como um valor da chave composta, não houve repetição. Parcela vazia indica parcela única. Exigir igualdade dos demais campos. O 592 precisa de tipo de contraparte para escolher entre clientes e fornecedores.
- **591, 624 e 625.** A combinação de data da captura, filial, produto pai e componente cobriu todo o 591 sem colisão. No 624, retirar número de lote vazio e usar o controle de lote deixa duas linhas incompletas. No 625 há quatro locais em branco. Nos saldos e custos diários usar posição por data, sem soma histórica.
- **617, 619 e 629.** As chaves propostas têm colisões. Solicitar identificador técnico de movimento ou item. Conciliar pedidos do site com o 150 antes de combinar os canais.

## Vínculos opcionais e critérios dos indicadores

A Silver mantém todas as movimentações do 592. A ausência de título ou nota pode ser legítima. Apurar separadamente os casos sem vínculo aplicável, os casos com dados insuficientes e os vínculos ambíguos. Só medir falhas entre registros que exigem a relação após validar os critérios de elegibilidade.

Os critérios abaixo foram observados no Nexus original e aguardam validação para os novos indicadores.

- PMR (financeiro/pmr_engine.py) exige correspondência do movimento com o título a receber e deste com a nota de saída. O cadastro do cliente enriquece os registros via junção à esquerda.
- PMP (financeiro/pmp_engine.py) exige título a pagar. A nota de entrada é opcional. A ponderação usa o valor pago. Evitar a alternativa de relacionar somente pelo fornecedor.
- No 589, a soma de f1_valbrut por item pode multiplicar o valor do documento. Com filial, série, documento, fornecedor e loja, 80.629 grupos com itens distintos apresentaram um único valor bruto positivo em 20/12/2026. Validar a chave de cabeçalho antes de somar compras.
- PME (financeiro/pme_engine.py) usa o código de produto do catálogo para os saldos 619, entradas 589 e movimentos 617. Consolida os saldos por produto e mês. Validar os filtros de tipo, filial, TES e movimento antes de adotar os critérios de estoque.

## Reproduzir a análise

Execute a partir da raiz do Nexus em PowerShell, preferencialmente entre ciclos. O primeiro comando de análise percorre toda a Bronze e pode levar vários minutos. Os contêineres temporários usam o serviço Silver, sem credenciais da Gobi. Somente agregados são gravados em data/perfil.

```powershell
docker compose build silver
New-Item -ItemType Directory -Force data/perfil
docker compose run --rm --no-deps -T -v "${PWD}/data/perfil:/out" silver python -u profile_nexus.py
docker compose run --rm --no-deps -T silver python check_grain.py
docker compose run --rm --no-deps -T -v "${PWD}/data/perfil:/out" silver python dictionary_nexus.py /out /out/DICIONARIO.md
```

Para recalcular apenas algumas fontes, passe os códigos como argumentos de profile_nexus.py. Os quatro cadastros de referência serão atualizados junto com elas. Confira o resultado local antes de atualizar a documentação pública.
