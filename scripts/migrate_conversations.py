"""Apply the conversation schema to the configured PostgreSQL database."""

from contextlib import closing
from pathlib import Path
import sys

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

from core.db.connection import get_connection


def main():
    migration = root / "core/db/migrations/001_conversations.sql"
    with closing(get_connection()) as connection, connection.cursor() as cursor:
        cursor.execute(migration.read_text(encoding="utf-8"))
    print("Conversation schema ready.")


if __name__ == "__main__":
    main()
