-- ============================================================
-- Gestão de Periféricos — Schema do banco de dados (PostgreSQL)
-- Empresa fictícia: TechCorp (todos os dados abaixo são de exemplo)
--
-- Como criar o banco e as tabelas:
--   createdb gestao_perifericos
--   psql -d gestao_perifericos -f banco/schema.sql
--
-- As credenciais de conexão ficam no arquivo .env (não versionado):
--   DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
-- ============================================================

CREATE TABLE IF NOT EXISTS kits (
    id SERIAL PRIMARY KEY,
    nome VARCHAR NOT NULL UNIQUE,
    itens TEXT,
    valor NUMERIC(10, 2) NOT NULL DEFAULT 0,
    ativo BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS cargos (
    id SERIAL PRIMARY KEY,
    nome VARCHAR NOT NULL UNIQUE,
    kit_id INTEGER REFERENCES kits(id),
    perfil_notebook VARCHAR,
    modelos_sugeridos VARCHAR,
    ativo BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS solicitacoes (
    id SERIAL PRIMARY KEY,
    nome VARCHAR,
    matricula VARCHAR,
    cargo VARCHAR,
    centro_custo VARCHAR,
    projeto VARCHAR,
    kit_perifericos VARCHAR,
    status VARCHAR NOT NULL DEFAULT 'Triagem',
    ativo INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS auditoria (
    id SERIAL PRIMARY KEY,
    tabela VARCHAR NOT NULL,
    registro_id INTEGER,
    acao VARCHAR NOT NULL,
    dados_antes JSONB,
    dados_depois JSONB,
    usuario VARCHAR NOT NULL DEFAULT 'admin',
    criado_em TIMESTAMP NOT NULL DEFAULT NOW()
);

-- ------------------------------------------------------------
-- Dados fictícios de exemplo (TechCorp) — ajuste ou apague
-- ------------------------------------------------------------
INSERT INTO kits (nome, itens, valor) VALUES
    ('Kit Desenvolvedor', 'Notebook, monitor 24", teclado, mouse, headset', 8500.00),
    ('Kit Suporte', 'Notebook, headset, mouse', 5200.00),
    ('Kit Administrativo', 'Notebook, monitor 21", teclado, mouse', 4800.00)
ON CONFLICT (nome) DO NOTHING;

INSERT INTO cargos (nome, kit_id, perfil_notebook, modelos_sugeridos) VALUES
    ('Desenvolvedor Júnior', 1, 'Intermediário', 'Dell Latitude 5540; Lenovo ThinkPad T14'),
    ('Analista de Suporte', 2, 'Básico', 'Dell Latitude 3440; HP ProBook 440'),
    ('Assistente Administrativo', 3, 'Básico', 'Dell Inspiron 15; Lenovo IdeaPad 1')
ON CONFLICT (nome) DO NOTHING;
