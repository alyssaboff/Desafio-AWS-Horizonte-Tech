# Desafio 1 - Horizonte Tech (AWS)

Projeto do Desafio 1 (Turma SEP26): levei o corpus de politicas internas da Horizonte Tech (12 arquivos Markdown + `metadados.csv`) e o assistente de perguntas e respostas para rodar na AWS usando S3, Lambda, Glue Data Catalog, Athena e Amazon Bedrock.

## O que tem nesse repositorio
- `README.md`: resumo do projeto, escolhas que fiz, custo estimado e como usei IA.
- `saidas.md`: todas as evidencias em texto puro, na ordem das Partes 0 a 5.
- `reflexao.md`: minhas respostas as 3 perguntas de reflexao.
- `infra/iam-policy-lambda-ingestao.json`: politica IAM minima da funcao Lambda.
- `src/lambda_function.py`: codigo da Lambda que recebe o evento do S3 e evita duplicidade.
- `src/assistente_bedrock.py`: assistente lendo direto do S3 e chamando o Amazon Nova Pro no Bedrock.
- `sql/consultas_athena.sql`: SQL para criar as tabelas no catalogo e rodar as consultas no Athena.

## Principais escolhas e trade-offs
- **Tabelas criadas direto via SQL no Athena em vez de Crawler do Glue:** escolhi fazer na mao com `CREATE EXTERNAL TABLE` e `MSCK REPAIR TABLE` porque nao gera custo de crawler e me deu controle exato das colunas e da particao. O lado ruim e que nao detecta mudanca de estrutura sozinho.
- **Particao por `status` (`vigente` e `revogada`) na tabela `chunks`:** faz sentido porque o assistente so usa o que esta vigente (deixando a `POL-004` de fora). Mesmo com poucos dados, deu para medir a diferenca no Athena: caiu de 5.75 KB para 4.95 KB (-13.9%). Em troca, da um pouquinho mais de trabalho para organizar as pastas no S3.
- **Idempotencia com arquivo JSON no S3 (`trusted/ingestao_manifesto/`):** bem mais simples e barato do que subir um DynamoDB para 13 arquivos. O ponto chato foi descobrir na pratica que precisava liberar `s3:ListBucket` so para esse prefixo para o S3 nao devolver `AccessDenied`.
- **Modelo `amazon.nova-pro-v1:0` no Bedrock com `temperature=0.0`:** estava ativo na minha conta em `us-east-1`, respondeu rapido (media de 622 ms) e saiu bem barato (US$ 0.0012 no teste inteiro). A desvantagem e que em algumas perguntas ele ficou curto demais e cortou detalhes uteis que estavam no texto.

## Custo estimado
No teste real de 31/12/2026 o `Month-to-date cost` no Billing ainda mostrava **US$ 0.00** (como os dados levam ate 24h para aparecer). Fazendo a conta mensal estimada (1.000 perguntas/mes no Bedrock, 100 execucoes de Lambda, 100 consultas no Athena e menos de 1 MB no S3), fica em torno de **US$ 0.15/mes**, bem abaixo do teto de US$ 5.00 do desafio. O detalhamento esta na Parte 5 do `saidas.md`.

## Como usei IA
Realizei manualmente a implementação do projeto no console da AWS, incluindo a criação e configuração dos recursos, execução dos scripts Python (lambda_function.py e assistente_bedrock.py), configuração das permissões IAM, elaboração das queries do Athena e realização dos testes na minha própria conta da AWS (836986223993, us-east-1). Os resultados documentados em saidas.md foram obtidos a partir das execuções reais realizadas no ambiente.Useii o Gemini mais como ajuda técnica para esclarecer dúvidas sobre trechos mais complexos de código Python, estruturação de políticas IAM e elaboração de consultas SQL no Athena, algumas partes fiquei com muita dúvida.

- **O que aceitei da IA:** ajuda emestruturação de trechos específicos de código Python e na sintaxe das consultas SQL do Athena, além de orientações sobre a configuração de permissões necessárias para os testes..
- **O que recusei ou mudei:** a sugestão inicial de realizar toda a implementação pelo AWS CLI no computador local. Optei por utilizar o console da AWS e o CloudShell, pois não havia configurado o ambiente local. Também ajustei a política IAM após identificar um erro AccessDenied durante os testes, adicionando s3:ListBucket com restrição ao prefixo trusted/ingestao_manifesto/*.
