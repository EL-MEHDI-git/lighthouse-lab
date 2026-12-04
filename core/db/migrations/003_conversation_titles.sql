BEGIN;

-- false: the title is still the first message (provisional, e.g. "Bonjour").
-- true: the title was written by the model; it is never generated again.
ALTER TABLE conversations
    ADD COLUMN IF NOT EXISTS title_generated BOOLEAN NOT NULL DEFAULT false;

COMMIT;
