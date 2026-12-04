-- One row per ingested document: where it comes from on the web.
-- Chunks in `documents` point here through `source` (the file name).
BEGIN;

CREATE TABLE IF NOT EXISTS sources (
    source TEXT PRIMARY KEY,
    domain TEXT NOT NULL,
    url TEXT
);

COMMIT;
