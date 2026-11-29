-- =====================================================================
-- 001_schema.sql — schema inicial
-- A tabela `promocoes` representa o ERP (sistema destino fictício).
-- Nada é apagado: reversões desativam registros e ficam na auditoria.
-- =====================================================================

-- Necessária para a restrição de não sobreposição de períodos (EXCLUDE ... gist)
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- ---------------------------------------------------------------------
-- Cadastros de referência (carregados de db/seed/*.csv)
-- ---------------------------------------------------------------------
CREATE TABLE filiais (
    cod_filial  text PRIMARY KEY,
    nome        text NOT NULL,
    cidade      text NOT NULL,
    uf          char(2) NOT NULL,
    situacao    text NOT NULL CHECK (situacao IN ('ativa', 'inativa'))
);

CREATE TABLE produtos (
    cod_produto text PRIMARY KEY,
    descricao   text NOT NULL,
    categoria   text NOT NULL,
    preco_atual numeric(12,2) NOT NULL CHECK (preco_atual > 0),
    custo       numeric(12,2) NOT NULL CHECK (custo > 0)
);

-- ---------------------------------------------------------------------
-- Usuários e perfis
-- ---------------------------------------------------------------------
CREATE TABLE usuarios (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email       text NOT NULL UNIQUE,
    nome        text NOT NULL,
    senha_hash  text NOT NULL,
    perfil      text NOT NULL CHECK (perfil IN ('operador', 'aprovador')),
    ativo       boolean NOT NULL DEFAULT true,
    criado_em   timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- Lotes: cada envio (tela ou e-mail) vira um lote
-- ---------------------------------------------------------------------
CREATE TABLE lotes (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    codigo           text NOT NULL UNIQUE,              -- ex.: L-20261130-0001
    origem           text NOT NULL CHECK (origem IN ('web', 'email')),
    arquivo_nome     text,
    arquivo_hash     text,                              -- sha256: detecta reenvio do mesmo arquivo
    enviado_por      bigint REFERENCES usuarios(id),    -- quando veio pela tela
    remetente_email  text,                              -- quando veio por e-mail
    data_referencia  date NOT NULL,                     -- "hoje" usado nas regras de data
    recebido_em      timestamptz NOT NULL DEFAULT now(),
    status           text NOT NULL DEFAULT 'processado'
                     CHECK (status IN ('processado', 'revertido')),
    total_linhas     int NOT NULL DEFAULT 0,            -- foto do resultado no processamento
    qtd_cadastradas  int NOT NULL DEFAULT 0,
    qtd_revisao      int NOT NULL DEFAULT 0,
    qtd_rejeitadas   int NOT NULL DEFAULT 0,
    revertido_por    bigint REFERENCES usuarios(id),
    revertido_em     timestamptz,
    motivo_reversao  text,
    CHECK (enviado_por IS NOT NULL OR remetente_email IS NOT NULL),
    CHECK (status <> 'revertido'
           OR (revertido_por IS NOT NULL AND revertido_em IS NOT NULL AND motivo_reversao IS NOT NULL))
);

-- ---------------------------------------------------------------------
-- Linhas do lote: tudo que chegou, como chegou e o que foi decidido
-- ---------------------------------------------------------------------
CREATE TABLE linhas_lote (
    id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    lote_id            bigint NOT NULL REFERENCES lotes(id),
    id_linha           text,                     -- id da planilha (pode vir repetido ou vazio)
    numero_linha       int NOT NULL,             -- posição no arquivo
    dados_originais    jsonb NOT NULL,           -- a linha exatamente como veio
    -- valores após normalização (nulos quando não foi possível interpretar)
    cod_produto        text,
    cod_filial         text,
    preco_promocional  numeric(12,2),
    data_inicio        date,
    data_fim           date,
    solicitante        text,
    normalizacoes      jsonb NOT NULL DEFAULT '[]',  -- o que a regra corrigiu (ex.: "f04" -> "F04")
    correcao_sugerida  jsonb,                        -- ex.: {"data_inicio": "...", "data_fim": "..."}
    -- resultado da validação (não muda depois) x situação atual (muda com decisões/reversão)
    classificacao      text NOT NULL CHECK (classificacao IN ('cadastrada', 'revisao', 'rejeitada')),
    status             text NOT NULL CHECK (status IN
                       ('cadastrada', 'pendente', 'aprovada', 'reprovada', 'rejeitada', 'revertida'))
);

CREATE INDEX ix_linhas_lote_lote   ON linhas_lote (lote_id);
CREATE INDEX ix_linhas_lote_status ON linhas_lote (status);

-- Uma linha pode ter vários motivos; o status final é o mais grave
CREATE TABLE motivos_linha (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    linha_id       bigint NOT NULL REFERENCES linhas_lote(id),
    codigo         text NOT NULL,      -- ex.: FILIAL_INEXISTENTE, ABAIXO_DO_CUSTO
    severidade     text NOT NULL CHECK (severidade IN ('rejeicao', 'revisao')),
    mensagem       text NOT NULL,      -- texto determinístico da regra
    explicacao_ia  text                -- explicação em linguagem simples (opcional)
);

CREATE INDEX ix_motivos_linha ON motivos_linha (linha_id);
CREATE INDEX ix_motivos_codigo ON motivos_linha (codigo);

-- ---------------------------------------------------------------------
-- Promoções cadastradas = o "ERP"
-- ---------------------------------------------------------------------
CREATE TABLE promocoes (
    id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    linha_id           bigint NOT NULL UNIQUE REFERENCES linhas_lote(id),
    lote_id            bigint NOT NULL REFERENCES lotes(id),
    cod_produto        text NOT NULL REFERENCES produtos(cod_produto),
    cod_filial         text NOT NULL REFERENCES filiais(cod_filial),
    preco_promocional  numeric(12,2) NOT NULL CHECK (preco_promocional > 0),
    data_inicio        date NOT NULL,
    data_fim           date NOT NULL,
    origem             text NOT NULL CHECK (origem IN ('automatica', 'aprovacao')),
    ativa              boolean NOT NULL DEFAULT true,
    cadastrada_em      timestamptz NOT NULL DEFAULT now(),
    desativada_em      timestamptz,
    desativada_por     bigint REFERENCES usuarios(id),
    CHECK (data_fim >= data_inicio),
    CHECK (ativa OR desativada_em IS NOT NULL),
    -- Última linha de defesa: o próprio banco impede duas promoções ATIVAS
    -- para o mesmo produto e filial com períodos que se cruzam.
    CONSTRAINT promocao_sem_sobreposicao EXCLUDE USING gist (
        cod_produto WITH =,
        cod_filial  WITH =,
        daterange(data_inicio, data_fim, '[]') WITH &&
    ) WHERE (ativa)
);

CREATE INDEX ix_promocoes_lote ON promocoes (lote_id);

-- ---------------------------------------------------------------------
-- Decisões do aprovador (revisão humana)
-- ---------------------------------------------------------------------
CREATE TABLE decisoes (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    linha_id       bigint NOT NULL REFERENCES linhas_lote(id),
    aprovador_id   bigint NOT NULL REFERENCES usuarios(id),
    decisao        text NOT NULL CHECK (decisao IN ('aprovar', 'aprovar_com_correcao', 'reprovar')),
    justificativa  text NOT NULL CHECK (length(trim(justificativa)) >= 10),
    decidido_em    timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ix_decisoes_linha ON decisoes (linha_id);

-- ---------------------------------------------------------------------
-- Auditoria: somente inserção (o banco bloqueia UPDATE e DELETE)
-- ---------------------------------------------------------------------
CREATE TABLE auditoria (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ocorrido_em  timestamptz NOT NULL DEFAULT now(),
    usuario_id   bigint REFERENCES usuarios(id),
    acao         text NOT NULL,      -- LOTE_ENVIADO, LINHA_APROVADA, LOTE_REVERTIDO, LOGIN...
    entidade     text NOT NULL,      -- lote, linha, promocao, usuario
    entidade_id  bigint,
    detalhes     jsonb NOT NULL DEFAULT '{}'
);

CREATE INDEX ix_auditoria_entidade ON auditoria (entidade, entidade_id);

CREATE FUNCTION bloquear_alteracao_auditoria() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'A tabela auditoria aceita apenas inserções';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER auditoria_somente_insercao
    BEFORE UPDATE OR DELETE ON auditoria
    FOR EACH ROW EXECUTE FUNCTION bloquear_alteracao_auditoria();

-- ---------------------------------------------------------------------
-- Execuções de IA: controle de custo e de falhas por chamada
-- ---------------------------------------------------------------------
CREATE TABLE execucoes_ia (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    lote_id         bigint REFERENCES lotes(id),
    linha_id        bigint REFERENCES linhas_lote(id),
    finalidade      text NOT NULL CHECK (finalidade IN
                    ('sugerir_codigo', 'resolver_divergencia', 'explicar_excecao', 'resumo_email')),
    modelo          text NOT NULL,
    tokens_entrada  int,
    tokens_saida    int,
    latencia_ms     int,
    sucesso         boolean NOT NULL,
    erro            text,
    criado_em       timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ix_execucoes_ia_lote ON execucoes_ia (lote_id);