CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS usuario (
    id_morador SERIAL PRIMARY KEY,
    nome VARCHAR(100) NOT NULL,
    status_ativo BOOLEAN DEFAULT TRUE,
    vetor_facial vector(128)
);

CREATE TABLE IF NOT EXISTS sessoes_tracking (
    id_sessao SERIAL PRIMARY KEY,
    id_morador INTEGER REFERENCES usuario(id_morador),
    track_id INTEGER NOT NULL,
    entrada TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    saida TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS sessoes_compra (
    id_sessao SERIAL PRIMARY KEY,
    id_morador INTEGER NOT NULL REFERENCES usuario(id_morador),
    inicio_sessao TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fim_sessao TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL DEFAULT 'EM_ANDAMENTO',
    track_id_atual INTEGER
);

CREATE TABLE IF NOT EXISTS produto (
    id_produto SERIAL PRIMARY KEY,
    nome VARCHAR(120) NOT NULL,
    classe_modelo VARCHAR(100) NOT NULL UNIQUE,
    codigo_ean VARCHAR(32) NOT NULL DEFAULT '',
    peso DOUBLE PRECISION NOT NULL CHECK (peso > 0),
    descricao TEXT NOT NULL DEFAULT '',
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE produto ADD COLUMN IF NOT EXISTS peso DOUBLE PRECISION;
ALTER TABLE produto ADD COLUMN IF NOT EXISTS codigo_ean VARCHAR(32) NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS evento (
    id_event SERIAL PRIMARY KEY,
    tipo VARCHAR(100) NOT NULL,
    produto VARCHAR(100) NOT NULL,
    quantidade INTEGER NOT NULL DEFAULT 1,
    mao_id INTEGER,
    produto_id INTEGER,
    pontos_mao VARCHAR(100),
    metodo VARCHAR(100),
    interpretacao VARCHAR(100),
    data_inc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    video_path TEXT,
    video_status VARCHAR(24) NOT NULL DEFAULT 'nao_solicitado'
);

ALTER TABLE evento ADD COLUMN IF NOT EXISTS video_path TEXT;
ALTER TABLE evento ADD COLUMN IF NOT EXISTS video_status VARCHAR(24) NOT NULL DEFAULT 'nao_solicitado';
ALTER TABLE evento ADD COLUMN IF NOT EXISTS rosto_path TEXT;

CREATE INDEX IF NOT EXISTS idx_evento_data_inc ON evento (data_inc DESC);

CREATE TABLE IF NOT EXISTS variacao_balanca (
    id_variacao BIGSERIAL PRIMARY KEY,
    variacao_peso DOUBLE PRECISION NOT NULL,
    momento TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    data_mov DATE,
    hora_mov TIME,
    tipo_movimento VARCHAR(16),
    video_path TEXT,
    video_status VARCHAR(24) NOT NULL DEFAULT 'nao_solicitado',
    rosto_path TEXT,
    frame_gondola_path TEXT,
    frame_ambiente_path TEXT
);

ALTER TABLE variacao_balanca ADD COLUMN IF NOT EXISTS data_mov DATE;
ALTER TABLE variacao_balanca ADD COLUMN IF NOT EXISTS hora_mov TIME;
ALTER TABLE variacao_balanca ADD COLUMN IF NOT EXISTS tipo_movimento VARCHAR(16);
ALTER TABLE variacao_balanca ADD COLUMN IF NOT EXISTS video_path TEXT;
ALTER TABLE variacao_balanca ADD COLUMN IF NOT EXISTS video_status VARCHAR(24) NOT NULL DEFAULT 'nao_solicitado';
ALTER TABLE variacao_balanca ADD COLUMN IF NOT EXISTS rosto_path TEXT;
ALTER TABLE variacao_balanca ADD COLUMN IF NOT EXISTS frame_gondola_path TEXT;
ALTER TABLE variacao_balanca ADD COLUMN IF NOT EXISTS frame_ambiente_path TEXT;

UPDATE variacao_balanca
SET data_mov = COALESCE(data_mov, ((momento AT TIME ZONE 'UTC') AT TIME ZONE 'America/Sao_Paulo')::date),
    hora_mov = COALESCE(hora_mov, ((momento AT TIME ZONE 'UTC') AT TIME ZONE 'America/Sao_Paulo')::time(0)),
    tipo_movimento = COALESCE(tipo_movimento, CASE WHEN variacao_peso > 0 THEN 'entrada' ELSE 'saida' END)
WHERE data_mov IS NULL OR hora_mov IS NULL OR tipo_movimento IS NULL;

CREATE INDEX IF NOT EXISTS idx_variacao_balanca_momento ON variacao_balanca (momento DESC);
CREATE INDEX IF NOT EXISTS idx_variacao_retirada_momento
    ON variacao_balanca (momento, id_variacao) WHERE variacao_peso < 0;
CREATE INDEX IF NOT EXISTS idx_evento_interacao_data
    ON evento (data_inc, id_event) WHERE tipo = 'interacao_mao';

CREATE TABLE IF NOT EXISTS correlacao_retirada (
    id_retirada BIGSERIAL PRIMARY KEY,
    id_event INTEGER NOT NULL REFERENCES evento(id_event),
    id_variacao BIGINT NOT NULL REFERENCES variacao_balanca(id_variacao),
    id_produto INTEGER,
    nome_produto VARCHAR(120),
    codigo_ean VARCHAR(32) NOT NULL DEFAULT '',
    peso_produto DOUBLE PRECISION,
    quantidade INTEGER NOT NULL DEFAULT 1,
    timestamp_camera TIMESTAMPTZ,
    timestamp_balanca TIMESTAMPTZ,
    video_path TEXT,
    video_status VARCHAR(24) NOT NULL DEFAULT 'nao_solicitado',
    momento_retirada TIMESTAMPTZ NOT NULL,
    estado VARCHAR(24) NOT NULL DEFAULT 'confirmada',
    criada_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (id_event, id_variacao)
);

CREATE INDEX IF NOT EXISTS idx_correlacao_retirada_variacao
    ON correlacao_retirada (id_variacao);
CREATE INDEX IF NOT EXISTS idx_correlacao_retirada_criada
    ON correlacao_retirada (criada_em DESC);

ALTER TABLE correlacao_retirada ADD COLUMN IF NOT EXISTS id_produto INTEGER;
ALTER TABLE correlacao_retirada ADD COLUMN IF NOT EXISTS nome_produto VARCHAR(120);
ALTER TABLE correlacao_retirada ADD COLUMN IF NOT EXISTS codigo_ean VARCHAR(32) NOT NULL DEFAULT '';
ALTER TABLE correlacao_retirada ADD COLUMN IF NOT EXISTS peso_produto DOUBLE PRECISION;
ALTER TABLE correlacao_retirada ADD COLUMN IF NOT EXISTS quantidade INTEGER NOT NULL DEFAULT 1;
ALTER TABLE correlacao_retirada ADD COLUMN IF NOT EXISTS timestamp_camera TIMESTAMPTZ;
ALTER TABLE correlacao_retirada ADD COLUMN IF NOT EXISTS timestamp_balanca TIMESTAMPTZ;
ALTER TABLE correlacao_retirada ADD COLUMN IF NOT EXISTS video_path TEXT;
ALTER TABLE correlacao_retirada ADD COLUMN IF NOT EXISTS video_status VARCHAR(24) NOT NULL DEFAULT 'nao_solicitado';
ALTER TABLE correlacao_retirada ADD COLUMN IF NOT EXISTS rosto_path TEXT;

UPDATE correlacao_retirada c
SET id_produto = e.produto_id,
    nome_produto = COALESCE(p.nome, e.produto),
    peso_produto = p.peso,
    timestamp_camera = e.data_inc AT TIME ZONE 'UTC',
    timestamp_balanca = v.momento AT TIME ZONE 'UTC',
    video_path = e.video_path,
    video_status = e.video_status
FROM evento e CROSS JOIN variacao_balanca v
LEFT JOIN produto p ON p.id_produto = e.produto_id
WHERE e.id_event = c.id_event
  AND v.id_variacao = c.id_variacao
  AND (c.timestamp_camera IS NULL OR c.timestamp_balanca IS NULL
       OR c.video_status = 'nao_solicitado');

UPDATE correlacao_retirada c
SET codigo_ean = COALESCE(p.codigo_ean, '')
FROM produto p
WHERE p.id_produto = c.id_produto
  AND (c.codigo_ean IS NULL OR c.codigo_ean = '')
  AND COALESCE(p.codigo_ean, '') <> '';

CREATE OR REPLACE VIEW vw_tabela_fato AS
SELECT v.id_variacao,
       COALESCE(v.data_mov, ((v.momento AT TIME ZONE 'UTC') AT TIME ZONE 'America/Sao_Paulo')::date) AS data_mov,
       COALESCE(v.hora_mov, ((v.momento AT TIME ZONE 'UTC') AT TIME ZONE 'America/Sao_Paulo')::time(0)) AS hora_mov,
       v.momento AT TIME ZONE 'UTC' AS timestamp,
       COALESCE(v.tipo_movimento, CASE WHEN v.variacao_peso > 0 THEN 'entrada' ELSE 'saida' END) AS tipo_movimento,
       v.variacao_peso,
       COALESCE(NULLIF(c.codigo_ean, ''), NULLIF(p.codigo_ean, ''), '') AS codigo_ean,
       c.nome_produto,
       c.quantidade,
       c.peso_produto,
       (c.id_retirada IS NOT NULL) AS produto_identificado,
       (v.rosto_path IS NOT NULL) AS rosto_identificado,
       CASE
           WHEN c.id_retirada IS NOT NULL AND v.rosto_path IS NOT NULL THEN 'completa'
           WHEN c.id_retirada IS NOT NULL THEN 'so_produto'
           WHEN v.rosto_path IS NOT NULL THEN 'so_rosto'
           ELSE 'apenas_balanca'
       END AS classificacao,
       v.rosto_path,
       v.frame_gondola_path,
       v.frame_ambiente_path,
       v.video_path,
       v.video_status,
       c.id_retirada,
       c.id_event,
       c.estado
FROM variacao_balanca v
LEFT JOIN correlacao_retirada c ON c.id_variacao = v.id_variacao
LEFT JOIN produto p ON p.id_produto = c.id_produto
ORDER BY v.momento DESC, v.id_variacao DESC;

CREATE OR REPLACE VIEW vw_eficiencia_identificacao AS
SELECT count(*)::integer AS total,
       count(*) FILTER (WHERE produto_identificado)::integer AS com_produto,
       count(*) FILTER (WHERE rosto_identificado)::integer AS com_rosto,
       count(*) FILTER (WHERE classificacao = 'completa')::integer AS completas,
       CASE WHEN count(*) > 0 THEN round((100.0 * count(*) FILTER (WHERE produto_identificado)) / count(*), 1)::double precision ELSE 0.0 END AS pct_produto,
       CASE WHEN count(*) > 0 THEN round((100.0 * count(*) FILTER (WHERE rosto_identificado)) / count(*), 1)::double precision ELSE 0.0 END AS pct_rosto,
       CASE WHEN count(*) > 0 THEN round((100.0 * count(*) FILTER (WHERE classificacao = 'completa')) / count(*), 1)::double precision ELSE 0.0 END AS pct_completa
FROM vw_tabela_fato;




