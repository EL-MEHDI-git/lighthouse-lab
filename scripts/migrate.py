"""Bring an existing database up to date. Safe to run again at any time.

1. Apply every SQL file in core/db/migrations, in name order.
2. Record the original URL of each document already in the corpus.
3. Add those URLs to the passages saved in existing conversations.
"""

from contextlib import closing
from pathlib import Path
import sys

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

from core.config import DEFAULT_DOMAIN
from core.db.connection import get_connection, upsert_sources
from core.ingestion.loader import load_markdown_files

MIGRATIONS_DIR = root / "core/db/migrations"
DATA_DIR = root / "data/raw" / DEFAULT_DOMAIN

# Passages saved before source links existed get the URL of their document.
BACKFILL_SAVED_PASSAGES = """
    UPDATE conversation_messages AS message
    SET sources = (
        SELECT jsonb_agg(
                   CASE WHEN known.url IS NULL THEN passage
                        ELSE passage || jsonb_build_object('url', known.url) END
                   ORDER BY position)
        FROM jsonb_array_elements(message.sources) WITH ORDINALITY AS item(passage, position)
        LEFT JOIN sources AS known ON known.source = passage->>'source'
    )
    WHERE message.role = 'assistant'
      AND EXISTS (
          SELECT 1 FROM jsonb_array_elements(message.sources) AS passage
          WHERE NOT passage ? 'url'
      )
"""


def main():
    with closing(get_connection()) as connection:
        with connection.cursor() as cursor:
            for migration in sorted(MIGRATIONS_DIR.glob("*.sql")):
                cursor.execute(migration.read_text(encoding="utf-8"))
                print(f"Applied {migration.name}")

        with connection, connection.cursor() as cursor:
            documents = [{**doc, "domain": DEFAULT_DOMAIN} for doc in load_markdown_files(DATA_DIR)]
            upsert_sources(connection, documents)
            linked = sum(1 for doc in documents if doc["url"])
            print(f"Source links: {linked}/{len(documents)} documents have an original URL")

            cursor.execute(BACKFILL_SAVED_PASSAGES)
            print(f"Saved answers updated with links: {cursor.rowcount}")


if __name__ == "__main__":
    main()
