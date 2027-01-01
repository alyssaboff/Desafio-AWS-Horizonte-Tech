# Evidencias - Desafio 1: do dado ao assistente na nuvem

Conta AWS: 836986223993 | Regiao: us-east-1 | Perfil: AlunoAdmin

## Parte 0: Setup e menor privilegio

### Bucket S3 e prefixos
- Bucket: horizonte-tech-alessandra-boff-2026
- Prefixos criados:
  - raw/
  - trusted/
  - refined/

### Politica IAM minima (horizonte-lambda-ingestao-minima)
Anexada ao papel IAM: horizonte-lambda-ingestao-role

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "LerObjetosRaw",
      "Effect": "Allow",
      "Action": ["s3:GetObject"],
      "Resource": "arn:aws:s3:::horizonte-tech-alessandra-boff-2026/raw/*"
    },
    {
      "Sid": "ListarPrefixoManifestoIdempotencia",
      "Effect": "Allow",
      "Action": ["s3:ListBucket"],
      "Resource": "arn:aws:s3:::horizonte-tech-alessandra-boff-2026",
      "Condition": {
        "StringLike": {
          "s3:prefix": "trusted/ingestao_manifesto/*"
        }
      }
    },
    {
      "Sid": "RegistrarEstadoIdempotencia",
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject"],
      "Resource": "arn:aws:s3:::horizonte-tech-alessandra-boff-2026/trusted/ingestao_manifesto/*"
    },
    {
      "Sid": "LogsCloudWatchLambda",
      "Effect": "Allow",
      "Action": [
        "logs:CreateLogGroup",
        "logs:CreateLogStream",
        "logs:PutLogEvents"
      ],
      "Resource": "arn:aws:logs:us-east-1:836986223993:log-group:/aws/lambda/horizonte-ingestao-raw:*"
    }
  ]
}
```

### Justificativa de cada permissao
- s3:GetObject em raw/*: permite a funcao Lambda ler metadados (head_object) e objetos enviados na zona raw, sem acesso de escrita ou exclusao na origem.
- s3:ListBucket condicionado a s3:prefix = trusted/ingestao_manifesto/*: adicionado apos erro inicial de AccessDenied na checagem de manifesto inexistente. No S3, sem s3:ListBucket no prefixo, uma chamada get_object para chave ausente retorna 403 AccessDenied em vez de 404 NoSuchKey. A condicao mantem o menor privilegio.
- s3:GetObject e s3:PutObject em trusted/ingestao_manifesto/*: permite consultar e gravar o manifesto JSON de controle de idempotencia (ETag e tamanho em bytes) apenas nesse subprefixo.
- logs:CreateLogGroup, logs:CreateLogStream e logs:PutLogEvents no log group /aws/lambda/horizonte-ingestao-raw:*: permite gravar registros de execucao exclusivamente no CloudWatch da propria funcao Lambda.

### Teste de acesso negado
- Acao testada fora da politica: s3:ListAllMyBuckets (via evento {"teste_acesso_negado": true} na Lambda horizonte-ingestao-raw)
- RequestId: 9c244af8-dc29-4f32-a429-60d46c56f367
- Duracao: 341.22 ms | Billed Duration: 902 ms | Memory Size: 128 MB | Max Memory Used: 93 MB | Init Duration: 560.44 ms
- Saida em texto puro:

```json
{
  "teste": "s3:ListAllMyBuckets",
  "resultado": "ACESSO_NEGADO",
  "erro": "AccessDenied",
  "mensagem": "User: arn:aws:sts::836986223993:assumed-role/horizonte-lambda-ingestao-role/horizonte-ingestao-raw is not authorized to perform: s3:ListAllMyBuckets because no identity-based policy allows the s3:ListAllMyBuckets action"
}
```

---

## Parte 1: Ingestao por evento

### Configuracao do evento S3 -> Lambda
- Origem: bucket S3 horizonte-tech-alessandra-boff-2026
- Tipo de evento: Todos os eventos de criacao de objeto (s3:ObjectCreated:*)
- Filtro de prefixo: raw/
- Destino: arn:aws:lambda:us-east-1:836986223993:function:horizonte-ingestao-raw
- Runtime: Python 3.12 | Timeout: 30 segundos | Role: horizonte-lambda-ingestao-role

### Arquivos enviados para raw/ (13 arquivos)
- metadados.csv
- FAQ-001_perguntas_frequentes.md
- POL-001_onboarding.md ate POL-011_codigo_conduta.md

### Trecho do log no CloudWatch (execucao real)
- Log group: /aws/lambda/horizonte-ingestao-raw
- Log stream: 2026/12/31/[$LATEST]b0de4f8ece874df0ad61fe3aba9b96d4

Processamento inicial (arquivo novo):
```text
2026-12-31T23:53:51.403Z START RequestId: e2f30a23-dfa5-4022-93c4-38f93de897ca Version: $LATEST
2026-12-31T23:53:51.861Z {"status": "PROCESSADO", "bucket": "horizonte-tech-alessandra-boff-2026", "arquivo": "raw/POL-009_seguranca_...
2026-12-31T23:53:51.881Z END RequestId: e2f30a23-dfa5-4022-93c4-38f93de897ca
2026-12-31T23:53:51.881Z REPORT RequestId: e2f30a23-dfa5-4022-93c4-38f93de897ca Duration: 477.06 ms Billed Duration: 970 ms
```

### Teste de idempotencia (reenvio de POL-001_onboarding.md)
```text
2026-12-31T23:54:10.128Z START RequestId: 6b7c672f-3b69-472d-9f70-0495a3090eeb Version: $LATEST
2026-12-31T23:54:10.361Z {"status": "IGNORADO_DUPLICADO", "bucket": "horizonte-tech-alessandra-boff-2026", "arquivo": "raw/POL-001_on...
2026-12-31T23:54:10.381Z END RequestId: 6b7c672f-3b69-472d-9f70-0495a3090eeb
2026-12-31T23:54:10.381Z REPORT RequestId: 6b7c672f-3b69-472d-9f70-0495a3090eeb Duration: 251.97 ms Billed Duration: 252 ms
```

Resultado: o reenvio do mesmo arquivo com mesmo ETag e tamanho nao duplicou o manifesto em trusted/ingestao_manifesto/, sendo registrado como IGNORADO_DUPLICADO.

---

## Parte 2: Catalogo e consultas

### Tabelas criadas no AWS Glue Data Catalog (horizonte_db)
As tabelas foram registradas diretamente via DDL no Athena (CREATE EXTERNAL TABLE + MSCK REPAIR TABLE), evitando custo de execucao de crawler.

- horizonte_db.documentos (Parquet, 5.446 bytes, 12 registros)
  - Location: s3://horizonte-tech-alessandra-boff-2026/trusted/documentos/
  - Esquema: doc_id (string), titulo (string), area_responsavel (string), vigencia_inicio (string), versao (string), status (string), arquivo (string)

- horizonte_db.chunks (Parquet particionado por status)
  - Location: s3://horizonte-tech-alessandra-boff-2026/trusted/chunks/
  - Esquema: doc_id (string), secao (string), texto (string), particao status (string)
  - Particoes: status=vigente (7.388 bytes, 43 registros) e status=revogada (2.984 bytes, 3 registros)

### Consultas executadas no Athena e dados varridos medidos

1. Consulta 1 (SEM filtro de particao):
```sql
SELECT doc_id, secao, texto FROM horizonte_db.chunks;
```
- Linhas retornadas: 46
- Dados verificados: 5.75 KB

2. Consulta 2 (COM filtro de particao):
```sql
SELECT doc_id, secao, texto FROM horizonte_db.chunks WHERE status = 'vigente';
```
- Linhas retornadas: 43
- Dados verificados: 4.95 KB

3. Consulta 3 (JOIN entre documentos e chunks):
```sql
SELECT d.doc_id, d.titulo, d.area_responsavel, d.status, COUNT(c.secao) AS total_secoes
FROM horizonte_db.documentos d
JOIN horizonte_db.chunks c
  ON d.doc_id = c.doc_id AND d.status = c.status
GROUP BY d.doc_id, d.titulo, d.area_responsavel, d.status
ORDER BY d.doc_id;
```
- Linhas retornadas: 12 (soma de total_secoes = 46)
- Dados verificados: 2.09 KB

Resultado da Consulta 3:
| doc_id | titulo | area_responsavel | status | total_secoes |
| --- | --- | --- | --- | --- |
| FAQ-001 | Perguntas Frequentes de Novos Colaboradores | Pessoas e Cultura | vigente | 6 |
| POL-001 | Politica de Onboarding | Pessoas e Cultura | vigente | 3 |
| POL-002 | Politica de Ferias | Pessoas e Cultura | vigente | 4 |
| POL-003 | Politica de Beneficios | Pessoas e Cultura | vigente | 4 |
| POL-004 | Politica de Home Office (versao 1) | Pessoas e Cultura | revogada | 3 |
| POL-005 | Politica de Trabalho Hibrido (versao 2) | Pessoas e Cultura | vigente | 3 |
| POL-006 | Politica de Reembolso de Despesas | Financeiro | vigente | 4 |
| POL-007 | Politica de Avaliacao de Desempenho | Pessoas e Cultura | vigente | 4 |
| POL-008 | Politica de Desligamento | Pessoas e Cultura | vigente | 4 |
| POL-009 | Politica de Seguranca da Informacao | Seguranca da Informacao | vigente | 4 |
| POL-010 | Politica de Treinamento e Desenvolvimento | Pessoas e Cultura | vigente | 3 |
| POL-011 | Codigo de Conduta e Canal de Denuncias | Compliance | vigente | 4 |

### Justificativa da coluna de particao
A coluna status foi escolhida porque o padrao de consulta dominante do assistente e da operacao filtra apenas documentos vigentes (ignorando a politica revogada POL-004). Na medicao real do Athena, filtrar por WHERE status = 'vigente' reduziu os dados verificados de 5.75 KB para 4.95 KB (reducao de 0.80 KB, cerca de 13.9%), mesmo em um volume pequeno de dados. Em escala maior de politicas historicas revogadas, a economia cresce proporcionalmente.

---

## Parte 3: Qualidade e reconciliacao

### Quatro verificacoes de qualidade (zona trusted)
1. Contagem de registros:
   - documentos: 12 registros (esperado: 12) - aprovado
   - chunks: 46 registros (esperado: 46, sendo 43 vigente + 3 revogada) - aprovado
2. Valores nulos ou vazios:
   - documentos: 0 valores nulos em todas as 7 colunas - aprovado
   - chunks: 0 valores nulos e 0 textos vazios em todas as 4 colunas - aprovado
3. Duplicidade:
   - documentos (chave doc_id): 0 duplicados - aprovado
   - chunks (chave composta doc_id + secao): 0 duplicados - aprovado
4. Schema (colunas e tipos):
   - documentos: doc_id, titulo, area_responsavel, vigencia_inicio, versao, status, arquivo (todos string) - aprovado
   - chunks: doc_id, secao, texto (string) + particao status (string) - aprovado

### Falha de integracao detectada e tratada (registro)
Durante a ingestao da Parte 1, a primeira execucao da Lambda falhou com AccessDenied ao chamar GetObject em um manifesto ainda inexistente. A causa raiz foi a ausencia de s3:ListBucket condicionado ao prefixo trusted/ingestao_manifesto/*. A politica IAM foi ajustada com o menor privilegio possivel (Condition s3:prefix) e os 13 arquivos foram reenviados com sucesso.

### Tabela de reconciliacao raw x trusted
| Item | Zona raw | Zona trusted | Diferenca | Explicacao |
| --- | --- | --- | --- | --- |
| Documentos (metadados.csv / .md) | 12 | 12 | 0 | Todos os 12 documentos carregados sem perda. |
| Secoes totais (##) | 46 | 46 | 0 | Soma exata: 43 secoes em status=vigente + 3 secoes em status=revogada. |
| Secoes vigentes | 43 | 43 | 0 | POL-001(3), POL-002(4), POL-003(4), POL-005(3), POL-006(4), POL-007(4), POL-008(4), POL-009(4), POL-010(3), POL-011(4), FAQ-001(6). |
| Secoes revogadas | 3 | 3 | 0 | POL-004 (3 secoes) preservada na zona trusted para auditoria historica, porem isolada na particao status=revogada e excluida da busca do assistente. |

---

## Parte 4: Assistente no Amazon Bedrock

Configuracao:
- Fonte de dados: leitura direta de s3://horizonte-tech-alessandra-boff-2026/raw/ (metadados.csv e 12 arquivos .md)
- Modelo: amazon.nova-pro-v1:0 (Amazon Bedrock, us-east-1, temperature=0.0, maxTokens=180)
- Regra de vigencia: POL-004 (status=revogada) excluida do ranqueamento
- Threshold de similaridade (TF-IDF + cosseno): 0.20 (abaixo disso, nao chama o Bedrock e retorna STATUS: nao_encontrado)
- Tarifas de referencia Amazon Nova Pro (us-east-1, on-demand): US$ 0.0008 por 1.000 tokens de entrada e US$ 0.0032 por 1.000 tokens de saida

### Saida das 10 perguntas (extrativa e gerada)

[P01] VERSAO: extrativa
PERGUNTA: Com quantos dias de antecedência devo solicitar minhas férias?
RESPOSTA: A solicitação é feita no portal de Pessoas e Cultura com antecedência mínima de 30 dias em relação ao início das férias. O gestor direto aprova ou recusa em até 5 dias úteis.
FONTE: POL-002 - Política de Férias - Como solicitar
SCORE: 0.650
STATUS: encontrado

[P01] VERSAO: gerada
PERGUNTA: Com quantos dias de antecedência devo solicitar minhas férias?
RESPOSTA: Com antecedência mínima de 30 dias em relação ao início das férias.
FONTE: POL-002 - Política de Férias - Como solicitar
SCORE: 0.650
STATUS: encontrado
METRICAS: modelo=amazon.nova-pro-v1:0 | latencia_ms=589 | tokens_in=107 | tokens_out=19

[P02] VERSAO: extrativa
PERGUNTA: Quantos dias por semana posso trabalhar de forma remota?
RESPOSTA: O colaborador pode trabalhar de forma remota em até 3 dias por semana. Os dias presenciais obrigatórios são terça-feira e quinta-feira.
FONTE: POL-005 - Política de Trabalho Híbrido (versão 2) - Regra de trabalho remoto
SCORE: 0.432
STATUS: encontrado

[P02] VERSAO: gerada
PERGUNTA: Quantos dias por semana posso trabalhar de forma remota?
RESPOSTA: Até 3 dias por semana.
FONTE: POL-005 - Política de Trabalho Híbrido (versão 2) - Regra de trabalho remoto
SCORE: 0.432
STATUS: encontrado
METRICAS: modelo=amazon.nova-pro-v1:0 | latencia_ms=1116 | tokens_in=89 | tokens_out=9

[P03] VERSAO: extrativa
PERGUNTA: Qual é o valor do vale-refeição por dia?
RESPOSTA: O valor do vale-refeição é de 40 reais por dia útil trabalhado. O crédito é feito no primeiro dia útil de cada mês.
FONTE: POL-003 - Política de Benefícios - Vale-refeição
SCORE: 0.762
STATUS: encontrado

[P03] VERSAO: gerada
PERGUNTA: Qual é o valor do vale-refeição por dia?
RESPOSTA: O valor do vale-refeição é de 40 reais por dia útil trabalhado.
FONTE: POL-003 - Política de Benefícios - Vale-refeição
SCORE: 0.762
STATUS: encontrado
METRICAS: modelo=amazon.nova-pro-v1:0 | latencia_ms=666 | tokens_in=90 | tokens_out=20

[P04] VERSAO: extrativa
PERGUNTA: Qual é o prazo para enviar uma nota fiscal de reembolso?
RESPOSTA: A nota fiscal deve ser enviada no portal Financeiro em até 15 dias corridos após a data da despesa. Notas enviadas fora do prazo não são reembolsadas.
FONTE: POL-006 - Política de Reembolso de Despesas - Prazo para envio
SCORE: 0.617
STATUS: encontrado

[P04] VERSAO: gerada
PERGUNTA: Qual é o prazo para enviar uma nota fiscal de reembolso?
RESPOSTA: O prazo para enviar uma nota fiscal de reembolso é de até 15 dias corridos após a data da despesa.
FONTE: POL-006 - Política de Reembolso de Despesas - Prazo para envio
SCORE: 0.617
STATUS: encontrado
METRICAS: modelo=amazon.nova-pro-v1:0 | latencia_ms=555 | tokens_in=100 | tokens_out=29

[P05] VERSAO: extrativa
PERGUNTA: Qual é o tamanho mínimo da senha corporativa?
RESPOSTA: As senhas devem ter no mínimo 12 caracteres, com letras, números e símbolos. A troca de senha é obrigatória a cada 180 dias.
FONTE: POL-009 - Política de Segurança da Informação - Senhas
SCORE: 0.683
STATUS: encontrado

[P05] VERSAO: gerada
PERGUNTA: Qual é o tamanho mínimo da senha corporativa?
RESPOSTA: 12 caracteres
FONTE: POL-009 - Política de Segurança da Informação - Senhas
SCORE: 0.683
STATUS: encontrado
METRICAS: modelo=amazon.nova-pro-v1:0 | latencia_ms=325 | tokens_in=94 | tokens_out=5

[P06] VERSAO: extrativa
PERGUNTA: Em quais meses acontece a avaliação de desempenho?
RESPOSTA: A avaliação de desempenho ocorre duas vezes por ano, nos meses de junho e dezembro.
FONTE: POL-007 - Política de Avaliação de Desempenho - Ciclo
SCORE: 0.602
STATUS: encontrado

[P06] VERSAO: gerada
PERGUNTA: Em quais meses acontece a avaliação de desempenho?
RESPOSTA: Junho e dezembro.
FONTE: POL-007 - Política de Avaliação de Desempenho - Ciclo
SCORE: 0.602
STATUS: encontrado
METRICAS: modelo=amazon.nova-pro-v1:0 | latencia_ms=439 | tokens_in=74 | tokens_out=6

[P07] VERSAO: extrativa
PERGUNTA: Em quantos dias devo devolver o notebook após o desligamento?
RESPOSTA: O colaborador deve devolver notebook, monitor, cadeira e crachá em até 5 dias úteis após o último dia de trabalho. A devolução é agendada com o time de TI.
FONTE: POL-008 - Política de Desligamento - Devolução de equipamentos
SCORE: 0.346
STATUS: encontrado

[P07] VERSAO: gerada
PERGUNTA: Em quantos dias devo devolver o notebook após o desligamento?
RESPOSTA: Em até 5 dias úteis após o último dia de trabalho.
FONTE: POL-008 - Política de Desligamento - Devolução de equipamentos
SCORE: 0.346
STATUS: encontrado
METRICAS: modelo=amazon.nova-pro-v1:0 | latencia_ms=1011 | tokens_in=100 | tokens_out=14

[P08] VERSAO: extrativa
PERGUNTA: Posso colocar dados de clientes em uma ferramenta de inteligência artificial externa?
RESPOSTA: É proibido inserir dados de clientes, dados pessoais ou código-fonte proprietário em ferramentas de inteligência artificial externas sem aprovação prévia da área de Segurança da Informação. O pedido de aprovação é feito por chamado no portal de TI.
FONTE: POL-009 - Política de Segurança da Informação - Uso de ferramentas de inteligência artificial externas
SCORE: 0.763
STATUS: encontrado

[P08] VERSAO: gerada
PERGUNTA: Posso colocar dados de clientes em uma ferramenta de inteligência artificial externa?
RESPOSTA: Não, é proibido inserir dados de clientes em uma ferramenta de inteligência artificial externa sem aprovação prévia da área de Segurança da Informação. O pedido de aprovação deve ser feito por chamado no portal de TI.
FONTE: POL-009 - Política de Segurança da Informação - Uso de ferramentas de inteligência artificial externas
SCORE: 0.763
STATUS: encontrado
METRICAS: modelo=amazon.nova-pro-v1:0 | latencia_ms=581 | tokens_in=117 | tokens_out=50

[P09] VERSAO: extrativa
PERGUNTA: Qual é o orçamento anual de treinamento por colaborador?
RESPOSTA: Cada colaborador tem um orçamento anual de 2000 reais para treinamentos. O saldo não utilizado não é transferido para o ano seguinte.
FONTE: POL-010 - Política de Treinamento e Desenvolvimento - Orçamento
SCORE: 0.725
STATUS: encontrado

[P09] VERSAO: gerada
PERGUNTA: Qual é o orçamento anual de treinamento por colaborador?
RESPOSTA: 2000 reais
FONTE: POL-010 - Política de Treinamento e Desenvolvimento - Orçamento
SCORE: 0.725
STATUS: encontrado
METRICAS: modelo=amazon.nova-pro-v1:0 | latencia_ms=317 | tokens_in=89 | tokens_out=7

[P10] VERSAO: extrativa
PERGUNTA: Qual é a política de estacionamento da empresa?
RESPOSTA: Informacao nao encontrada nas politicas vigentes.
FONTE: nenhuma
SCORE: 0.000
STATUS: nao_encontrado

[P10] VERSAO: gerada
PERGUNTA: Qual é a política de estacionamento da empresa?
RESPOSTA: Informacao nao encontrada nas politicas vigentes.
FONTE: nenhuma
SCORE: 0.000
STATUS: nao_encontrado
METRICAS: modelo=nao_chamado | latencia_ms=0 | tokens_in=0 | tokens_out=0

### Tabela comparativa (extrativa x gerada)
| ID | Fonte | Score | Status | Fidelidade da gerada | Latencia (ms) | Tokens (in/out) | Custo estimado (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| P01 | POL-002 (Como solicitar) | 0.650 | encontrado | Fiel; omite canal (portal) e prazo do gestor (5 dias uteis) | 589 | 107 / 19 | 0.000146 |
| P02 | POL-005 (Regra de trabalho remoto) | 0.432 | encontrado | Fiel; omite dias presenciais obrigatorios (terca e quinta) | 1116 | 89 / 9 | 0.000100 |
| P03 | POL-003 (Vale-refeicao) | 0.762 | encontrado | Fiel; omite data do credito (1o dia util) | 666 | 90 / 20 | 0.000136 |
| P04 | POL-006 (Prazo para envio) | 0.617 | encontrado | Fiel; omite canal e regra de nao reembolso fora do prazo | 555 | 100 / 29 | 0.000173 |
| P05 | POL-009 (Senhas) | 0.683 | encontrado | Fiel, porem excessivamente curta (omite composicao e troca em 180 dias) | 325 | 94 / 5 | 0.000091 |
| P06 | POL-007 (Ciclo) | 0.602 | encontrado | Fiel e direta | 439 | 74 / 6 | 0.000078 |
| P07 | POL-008 (Devolucao de equipamentos) | 0.346 | encontrado | Fiel; omite demais itens e agendamento com TI | 1011 | 100 / 14 | 0.000125 |
| P08 | POL-009 (Uso de ferramentas de IA externas) | 0.763 | encontrado | Fiel e completa | 581 | 117 / 50 | 0.000254 |
| P09 | POL-010 (Orcamento) | 0.725 | encontrado | Fiel; omite que o saldo nao acumula | 317 | 89 / 7 | 0.000094 |
| P10 | nenhuma | 0.000 | nao_encontrado | Correto: modelo nao foi chamado | 0 | 0 / 0 | 0.000000 |

Totais do teste (P01 a P09): 860 tokens de entrada, 159 tokens de saida, latencia media de 622 ms, custo total estimado de US$ 0.0012.

---

## Parte 5: Custo e operacao

### Premissas e estimativa de custo mensal (AWS Pricing Calculator / precos publicos us-east-1)
- Armazenamento Amazon S3 Standard: menos de 1 MB (13 arquivos em raw, 3 Parquets em trusted, logs/resultados em refined) -> US$ 0.00 / mes (arredondado; menos de US$ 0.01)
- AWS Lambda (128 MB, Python 3.12): estimativa de 100 invocacoes/mes com duracao media de 0.5 s -> dentro do Free Tier (custo US$ 0.00 / mes)
- Amazon Athena: estimativa de 100 consultas/mes varrendo ~5 KB cada (~0.5 MB/mes; US$ 5.00 por TB varrido) -> menos de US$ 0.01 / mes
- AWS Glue Data Catalog: 1 banco e 2 tabelas (DDL direto, sem crawler) -> dentro do Free Tier (US$ 0.00 / mes)
- Amazon Bedrock (amazon.nova-pro-v1:0, on-demand us-east-1): simulacao de 1.000 perguntas/mes (~96 tokens entrada e ~18 tokens saida por chamada, totalizando 96.000 tokens in e 18.000 tokens out) -> 0.077 + 0.058 = US$ 0.13 / mes
- Total mensal estimado: aproximadamente US$ 0.15 / mes (muito abaixo do limite de US$ 5.00 / mes do desafio e US$ 10.00 / mes do guia da turma)

- Verificacao real no Cost summary (Billing) em 31/12/2026: Month-to-date cost = US$ 0.00 (lembrando que o Explorador de Custos pode levar ate 24h para refletir gastos recentes).

### Localizacao dos logs de cada componente
- AWS Lambda (horizonte-ingestao-raw): CloudWatch Logs em /aws/lambda/horizonte-ingestao-raw (us-east-1)
- Amazon S3 (eventos de ingestao): manifestos de controle gravados em s3://horizonte-tech-alessandra-boff-2026/trusted/ingestao_manifesto/
- Amazon Athena (historico e resultados das consultas): s3://horizonte-tech-alessandra-boff-2026/refined/athena-results/ e aba Consultas recentes no console do Athena
- Amazon Bedrock: metricas de uso (latencia e tokens) registradas pela propria aplicacao em resultados_bedrock.txt (sem logging adicional de invocacao pago habilitado)

### Recursos criados e plano de limpeza
- Recursos ativos durante a avaliacao do PR: bucket S3 horizonte-tech-alessandra-boff-2026, politica IAM horizonte-lambda-ingestao-minima, perfil IAM horizonte-lambda-ingestao-role, funcao Lambda horizonte-ingestao-raw com gatilho S3 e tabelas Glue horizonte_db.documentos e horizonte_db.chunks.
- Recursos pagos continuos inexistentes: nao ha instancias EC2, bancos RDS, crawlers agendados nem Provisioned Throughput ativos.
- Limpeza pos-avaliacao (ou quando nao for mais necessario): esvaziar e excluir o bucket S3 horizonte-tech-alessandra-boff-2026, excluir a funcao Lambda horizonte-ingestao-raw, remover as tabelas no Glue Data Catalog e remover o perfil/politica IAM.
