"""
Tests de l'API (api/main.py) sans base ni modèle.

- `TestClient` (FastAPI) envoie de vraies requêtes HTTP à l'application, en mémoire,
  sans lancer de serveur.
- Une « fixture » pytest prépare ce dont un test a besoin : ici un faux stockage
  et un faux pipeline. Un test la reçoit simplement en la nommant en paramètre.
- Les doublures enregistrent leurs appels : on vérifie ainsi ce que l'API a
  envoyé à la base (les recherches sont-elles sauvegardées ?) sans PostgreSQL.
"""
import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import api.main as main
from core.db.conversations import ConversationNotFound
from core.understanding import Intent

CHAT_ID = str(uuid4())


class FakePipeline:
    """Remplace RAGPipeline.answer : renvoie une réponse fixe et note les appels."""

    def __init__(self, intent=Intent.QUESTION):
        self.intent = intent
        self.calls = []

    def answer(self, question, history):
        self.calls.append((question, history))
        searched = self.intent == Intent.QUESTION
        return {
            "answer": "MCP is an open standard [1].",
            "context": "",
            "sources": [{"id": 1, "source": "news_mcp.md", "url": "https://x", "content": "…"}] if searched else [],
            "searches": ["What is the Model Context Protocol?"] if searched else [],
            "intent": self.intent,
        }

    def answer_stream(self, question, history):
        """Même réponse, en événements, comme RAGPipeline.answer_stream."""
        result = self.answer(question, history)
        yield {"type": "status", "stage": "understanding"}
        if result["searches"]:
            yield {"type": "plan", "searches": result["searches"], "sources": result["sources"]}
        yield {"type": "status", "stage": "writing"}
        for word in ["MCP is ", "an open ", "standard [1]."]:
            yield {"type": "token", "text": word}
        yield {"type": "result", **result}


class FakeStore:
    """Remplace les fonctions de core/db/conversations.py utilisées par l'API."""

    def __init__(self, title_generated=False, previous=None):
        self.chat = {"id": CHAT_ID, "title": "New chat", "title_generated": title_generated, "version": 0}
        self.previous = previous
        self.saved = None
        self.deleted = []

    def prepare_turn(self, owner, chat_id, request_id, question, regenerate=False):
        if chat_id != CHAT_ID:
            raise ConversationNotFound()
        chat = {**self.chat, "replace_request_id": "last-turn"} if regenerate else self.chat
        return chat, [], self.previous

    def save_turn(self, owner, chat_id, request_id, version, question, answer, sources, searches=(),
                  title=None, replace_request_id=None):
        self.saved = {"question": question, "searches": list(searches), "title": title, "sources": sources,
                      "answer": answer, "replaces": replace_request_id}
        return {"id": request_id, "question": question, "answer": answer, "sources": sources,
                "searches": list(searches), "title": title or question}

    def rename_conversation(self, owner, chat_id, title):
        if chat_id != CHAT_ID:
            raise ConversationNotFound()
        return {"id": chat_id, "title": title}

    def delete_conversation(self, owner, chat_id):
        if chat_id != CHAT_ID:
            raise ConversationNotFound()
        self.deleted.append(chat_id)


@pytest.fixture
def app(monkeypatch):
    """Branche les doublures dans l'API et renvoie (client, store, pipeline, titres demandés)."""
    store, pipeline, title_calls = FakeStore(), FakePipeline(), []
    monkeypatch.setattr(main.conversations, "prepare_turn", store.prepare_turn)
    monkeypatch.setattr(main.conversations, "save_turn", store.save_turn)
    monkeypatch.setattr(main.conversations, "rename_conversation", store.rename_conversation)
    monkeypatch.setattr(main.conversations, "delete_conversation", store.delete_conversation)
    monkeypatch.setattr(main, "pipeline", pipeline)

    def fake_title(question, answer):
        title_calls.append(question)
        return "MCP explained"

    monkeypatch.setattr(main, "generate_title", fake_title)
    return TestClient(main.app), store, pipeline, title_calls


def send(client, question, chat_id=CHAT_ID):
    return client.post(f"/api/conversations/{chat_id}/messages",
                       json={"request_id": str(uuid4()), "question": question})


def test_a_question_is_answered_and_saved_with_its_searches(app):
    client, store, pipeline, _ = app

    response = send(client, "What is MCP?")

    assert response.status_code == 200
    body = response.json()
    assert body["searches"] == ["What is the Model Context Protocol?"]
    assert body["sources"][0]["source"] == "news_mcp.md"
    assert store.saved["searches"] == ["What is the Model Context Protocol?"]


def test_an_empty_question_is_rejected(app):
    client, store, pipeline, _ = app

    response = send(client, "   ")

    assert response.status_code == 422
    assert pipeline.calls == []   # le pipeline n'est même pas appelé


def test_an_unknown_chat_returns_404(app):
    client, *_ = app

    assert send(client, "What is MCP?", chat_id=str(uuid4())).status_code == 404


def test_the_title_is_generated_on_the_first_real_question(app):
    client, store, _, title_calls = app

    send(client, "What is MCP?")

    assert title_calls == ["What is MCP?"]
    assert store.saved["title"] == "MCP explained"


def test_small_talk_does_not_generate_a_title(app):
    client, store, pipeline, title_calls = app
    pipeline.intent = Intent.SMALL_TALK

    send(client, "hello")

    assert title_calls == []
    assert store.saved["title"] is None


def test_the_title_is_generated_only_once(app):
    client, store, _, title_calls = app
    store.chat["title_generated"] = True

    send(client, "And who wrote it?")

    assert title_calls == []


def test_a_retried_request_returns_the_saved_turn_without_answering_again(app):
    client, store, pipeline, _ = app
    store.previous = {"id": str(uuid4()), "question": "What is MCP?", "answer": "saved answer",
                      "sources": [], "searches": [], "title": "MCP explained"}

    response = send(client, "What is MCP?")

    assert response.json()["answer"] == "saved answer"
    assert pipeline.calls == []   # idempotence : pas de deuxième génération


def test_a_pipeline_failure_returns_503_and_saves_nothing(app, monkeypatch):
    client, store, pipeline, _ = app

    def crash(question, history):
        raise RuntimeError("Ollama is down")

    monkeypatch.setattr(pipeline, "answer", crash)

    response = send(client, "What is MCP?")

    assert response.status_code == 503
    assert store.saved is None


# --- Réponse en streaming ------------------------------------------------------

def stream(client, question, regenerate=False):
    """Envoie la question à la route de streaming et renvoie la liste des événements."""
    response = client.post(f"/api/conversations/{CHAT_ID}/messages/stream",
                           json={"request_id": str(uuid4()), "question": question, "regenerate": regenerate})
    assert response.status_code == 200
    # NDJSON : un objet JSON par ligne.
    return [json.loads(line) for line in response.text.splitlines() if line]


def test_stream_sends_sources_before_text_and_ends_with_the_saved_turn(app):
    client, store, _, _ = app

    events = stream(client, "What is MCP?")

    kinds = [event["type"] for event in events]
    assert kinds.index("plan") < kinds.index("token")      # citations cliquables pendant l'écriture
    assert kinds[-1] == "done"
    text = "".join(event["text"] for event in events if event["type"] == "token")
    assert text == "MCP is an open standard [1]."
    assert events[-1]["turn"]["answer"] == store.saved["answer"] == text
    assert events[-1]["turn"]["searches"] == ["What is the Model Context Protocol?"]


def test_stream_failure_is_an_error_event_and_saves_nothing(app, monkeypatch):
    client, store, pipeline, _ = app

    def crash(question, history):
        yield {"type": "status", "stage": "understanding"}
        raise RuntimeError("Ollama is down")

    monkeypatch.setattr(pipeline, "answer_stream", crash)

    events = stream(client, "What is MCP?")

    assert events[-1] == {"type": "error", "status": 503, "detail": "Lighthouse could not generate a response."}
    assert store.saved is None


def test_regenerate_replaces_the_last_turn(app):
    client, store, _, _ = app

    stream(client, "What is MCP?", regenerate=True)

    assert store.saved["replaces"] == "last-turn"


def test_a_normal_message_replaces_nothing(app):
    client, store, _, _ = app

    stream(client, "What is MCP?")

    assert store.saved["replaces"] is None


# --- Renommer, supprimer -------------------------------------------------------

def test_rename_trims_the_title(app):
    client, *_ = app

    response = client.patch(f"/api/conversations/{CHAT_ID}", json={"title": "  My   MCP notes "})

    assert response.status_code == 200
    assert response.json()["title"] == "My MCP notes"


def test_an_empty_title_is_rejected(app):
    client, *_ = app

    assert client.patch(f"/api/conversations/{CHAT_ID}", json={"title": "   "}).status_code == 422


def test_delete_removes_the_chat(app):
    client, store, *_ = app

    response = client.delete(f"/api/conversations/{CHAT_ID}")

    assert response.status_code == 204
    assert store.deleted == [CHAT_ID]


def test_deleting_an_unknown_chat_returns_404(app):
    client, *_ = app

    assert client.delete(f"/api/conversations/{uuid4()}").status_code == 404
