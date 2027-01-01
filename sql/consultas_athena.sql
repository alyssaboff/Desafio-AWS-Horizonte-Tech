-- Banco de dados no Glue Data Catalog
CREATE DATABASE IF NOT EXISTS horizonte_db;

-- Tabela documentos (Parquet, 7 colunas de metadados.csv)
CREATE EXTERNAL TABLE IF NOT EXISTS horizonte_db.documentos (
  doc_id string,
  titulo string,
  area_responsavel string,
  vigencia_inicio string,
  versao string,
  status string,
  arquivo string
)
STORED AS PARQUET
LOCATION 's3://horizonte-tech-alessandra-boff-2026/trusted/documentos/';

-- Tabela chunks (Parquet, particionada por status)
CREATE EXTERNAL TABLE IF NOT EXISTS horizonte_db.chunks (
  doc_id string,
  secao string,
  texto string
)
PARTITIONED BY (status string)
STORED AS PARQUET
LOCATION 's3://horizonte-tech-alessandra-boff-2026/trusted/chunks/';

-- Reconhecimento das particoes status=vigente e status=revogada
MSCK REPAIR TABLE horizonte_db.chunks;

-- Consulta 1: SEM filtro de particao (Dados verificados: 5.75 KB | 46 linhas)
SELECT doc_id, secao, texto
FROM horizonte_db.chunks;

-- Consulta 2: COM filtro de particao status = 'vigente' (Dados verificados: 4.95 KB | 43 linhas)
SELECT doc_id, secao, texto
FROM horizonte_db.chunks
WHERE status = 'vigente';

-- Consulta 3: JOIN entre documentos e chunks (Dados verificados: 2.09 KB | 12 linhas)
SELECT d.doc_id, d.titulo, d.area_responsavel, d.status, COUNT(c.secao) AS total_secoes
FROM horizonte_db.documentos d
JOIN horizonte_db.chunks c
  ON d.doc_id = c.doc_id AND d.status = c.status
GROUP BY d.doc_id, d.titulo, d.area_responsavel, d.status
ORDER BY d.doc_id;
