BEGIN;

-- The searches an answer ran (assistant rows only), e.g. ["What is contextual retrieval?"].
-- They tell the understanding call what the conversation is about, so a follow-up
-- like "and its drawbacks?" can be rewritten into a self-contained search.
ALTER TABLE conversation_messages
    ADD COLUMN IF NOT EXISTS searches JSONB NOT NULL DEFAULT '[]';

COMMIT;
