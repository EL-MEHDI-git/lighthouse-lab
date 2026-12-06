"""PostgreSQL storage for conversations and their retrieved passages."""

from contextlib import closing

from psycopg2.extras import Json, RealDictCursor

from core.db.connection import get_connection
from core.config import HISTORY_EXCHANGES
from core.memory.history import Exchange


class ConversationNotFound(Exception):
    pass


class ConversationConflict(Exception):
    pass


def list_conversations(owner_id):
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            """SELECT id, title FROM conversations
               WHERE owner_id = %s ORDER BY updated_at DESC, id""",
            (owner_id,),
        )
        return cursor.fetchall()


def create_conversation(owner_id, conversation_id):
    with closing(get_connection()) as conn, conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            "INSERT INTO conversations (id, owner_id) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING",
            (conversation_id, owner_id),
        )
        return _conversation(cursor, owner_id, conversation_id)


def _conversation(cursor, owner_id, conversation_id, *, lock=False):
    query = """SELECT id, title, title_generated, version FROM conversations
               WHERE owner_id = %s AND id = %s"""
    cursor.execute(query + (" FOR UPDATE" if lock else ""), (owner_id, conversation_id))
    row = cursor.fetchone()
    if row is None:
        raise ConversationNotFound()
    return row


def _turn(row):
    return {
        "id": row["request_id"],
        "question": row["question"],
        "answer": row["answer"],
        "sources": row["sources"],
        "searches": row["searches"],
    }


TURN_QUERY = """
    SELECT question.request_id, question.content AS question,
           answer.content AS answer, answer.sources, answer.searches
    FROM conversation_messages AS question
    JOIN conversation_messages AS answer
      ON answer.conversation_id = question.conversation_id
     AND answer.request_id = question.request_id
     AND answer.role = 'assistant'
    WHERE question.conversation_id = %s AND question.role = 'user'
"""


def get_conversation(owner_id, conversation_id):
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        chat = _conversation(cursor, owner_id, conversation_id)
        cursor.execute(TURN_QUERY + " ORDER BY question.position", (conversation_id,))
        return {**chat, "turns": [_turn(row) for row in cursor.fetchall()]}


def _previous_turn(cursor, conversation_id, request_id, question):
    cursor.execute(TURN_QUERY + " AND question.request_id = %s", (conversation_id, request_id))
    row = cursor.fetchone()
    if row is None:
        return None
    if row["question"] != question:
        raise ConversationConflict()
    return _turn(row)


def prepare_turn(owner_id, conversation_id, request_id, question, regenerate=False):
    """Read what a new answer needs: the chat, its recent history, or the saved turn
    if this request was already answered (a retried request).

    With `regenerate`, the last turn is the one being replaced: it must ask the same
    question, it is left out of the history, and `chat["replace_request_id"]` names it
    for save_turn.
    """
    with closing(get_connection()) as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        chat = _conversation(cursor, owner_id, conversation_id)
        previous = _previous_turn(cursor, conversation_id, request_id, question)
        if previous is not None:
            return chat, [], {**previous, "title": chat["title"]}

        # Les derniers échanges complets (un de plus si le dernier va être remplacé).
        cursor.execute(
            TURN_QUERY + " ORDER BY question.position DESC LIMIT %s",
            (conversation_id, HISTORY_EXCHANGES + (1 if regenerate else 0)),
        )
        rows = cursor.fetchall()
        if regenerate:
            if not rows or rows[0]["question"] != question:
                raise ConversationConflict()
            chat = {**chat, "replace_request_id": rows[0]["request_id"]}
            rows = rows[1:]
        history = [Exchange(row["question"], row["answer"], row["searches"]) for row in reversed(rows)]
        return chat, history, None


def save_turn(owner_id, conversation_id, request_id, version, question, answer, sources,
              searches=(), title=None, replace_request_id=None):
    """Save one exchange. `searches` are the searches the answer ran (empty for small talk);
    `title` is the generated title, or None to keep the current one; `replace_request_id`
    names the turn this one replaces (regenerate), deleted in the same transaction.

    `version` is the chat version read before generating: if anything changed the chat
    since (another tab), the write is refused rather than mixed in.
    The first message stays as a provisional title until a generated title replaces it,
    once: `title_generated` stops any later or concurrent request from renaming the chat.
    """
    with closing(get_connection()) as conn, conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        chat = _conversation(cursor, owner_id, conversation_id, lock=True)
        previous = _previous_turn(cursor, conversation_id, request_id, question)
        if previous is not None:
            return {**previous, "title": chat["title"]}
        if chat["version"] != version:
            raise ConversationConflict()

        if replace_request_id is not None:
            cursor.execute(
                "DELETE FROM conversation_messages WHERE conversation_id = %s AND request_id = %s",
                (conversation_id, replace_request_id),
            )
        # Positions continue after the last message: they only order the messages.
        cursor.execute(
            "SELECT COALESCE(MAX(position), 0) AS last FROM conversation_messages WHERE conversation_id = %s",
            (conversation_id,),
        )
        last = cursor.fetchone()["last"]
        cursor.executemany(
            """INSERT INTO conversation_messages
               (conversation_id, position, request_id, role, content, sources, searches)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            [
                (conversation_id, last + 1, request_id, "user", question, Json([]), Json([])),
                (conversation_id, last + 2, request_id, "assistant", answer, Json(sources),
                 Json(list(searches))),
            ],
        )
        cursor.execute(
            """UPDATE conversations SET version = version + 1, updated_at = now(),
                   title = CASE WHEN %(title)s::text IS NOT NULL AND NOT title_generated THEN %(title)s
                                WHEN version = 0 THEN left(%(question)s, 120)
                                ELSE title END,
                   title_generated = title_generated OR %(title)s::text IS NOT NULL
               WHERE id = %(id)s
               RETURNING title""",
            {"title": title, "question": question, "id": conversation_id},
        )
        return {
            "id": request_id, "question": question, "answer": answer, "sources": sources,
            "searches": list(searches), "title": cursor.fetchone()["title"],
        }


def rename_conversation(owner_id, conversation_id, title):
    """Give the chat a title chosen by the user; it is never replaced by a generated one."""
    with closing(get_connection()) as conn, conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            """UPDATE conversations SET title = %s, title_generated = true
               WHERE owner_id = %s AND id = %s
               RETURNING id, title""",
            (title, owner_id, conversation_id),
        )
        row = cursor.fetchone()
        if row is None:
            raise ConversationNotFound()
        return row


def delete_conversation(owner_id, conversation_id):
    """Delete the chat; its messages and passages go with it (ON DELETE CASCADE)."""
    with closing(get_connection()) as conn, conn, conn.cursor() as cursor:
        cursor.execute(
            "DELETE FROM conversations WHERE owner_id = %s AND id = %s RETURNING id",
            (owner_id, conversation_id),
        )
        if cursor.fetchone() is None:
            raise ConversationNotFound()
