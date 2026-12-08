-- =============================================================================
-- Memória de conversa (E7) - schema chat
--
-- Guarda as conversas do chat, separado dos DADOS (dw) e do CONHECIMENTO
-- (rag). Os agentes não leem nem escrevem aqui: quem usa este schema é a
-- API (scripts/interface/conversas.py). O agente_leitura continua só com
-- SELECT no dw, então o SQL gerado pela LLM não alcança as conversas.
--
-- Idempotente: conversas.py roda este script na primeira vez que a API
-- precisa do schema. Pode rodar à mão também:
--   docker compose exec -T db psql -U analytics -d analytics < sql/chat_schema.sql
-- =============================================================================
CREATE SCHEMA IF NOT EXISTS chat;

CREATE TABLE IF NOT EXISTS chat.conversas (
    id             UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    titulo         TEXT,                                 -- primeira pergunta, resumida
    criada_em      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    atualizada_em  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS chat.mensagens (
    id                     BIGSERIAL    PRIMARY KEY,
    conversa_id            UUID         NOT NULL REFERENCES chat.conversas(id) ON DELETE CASCADE,
    pergunta               TEXT         NOT NULL,        -- como o gestor escreveu
    pergunta_interpretada  TEXT         NOT NULL,        -- como o sistema entendeu (skill continuidade)
    resposta               TEXT,
    intencao               TEXT,
    criada_em              TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS mensagens_conversa_idx ON chat.mensagens (conversa_id, id);
