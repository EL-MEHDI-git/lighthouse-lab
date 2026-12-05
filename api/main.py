"""Local HTTP entry point for the Lighthouse workspace."""

import logging
import os
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from psycopg2 import Error as DatabaseError
from pydantic import BaseModel, Field

from core.db import conversations
from core.generation.titles import generate_title
from core.rag.pipeline import RAGPipeline
from core.understanding import Intent

logger = logging.getLogger(__name__)
app = FastAPI(title="Lighthouse Lab")
pipeline = RAGPipeline()
LOCAL_OWNER = os.getenv("LIGHTHOUSE_LOCAL_OWNER", "local")


class AskRequest(BaseModel):
    question: str = Field(max_length=4000)
    session_id: UUID


class Passage(BaseModel):
    id: int
    source: str | None
    url: str | None = None
    content: str


class AskResponse(BaseModel):
    answer: str
    sources: list[Passage]


@app.post("/api/ask")
def ask(request: AskRequest) -> AskResponse:
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Saisis une question.")

    try:
        result = pipeline.ask(question, session_id=str(request.session_id))
    except Exception:
        logger.exception("RAG query failed")
        raise HTTPException(
            status_code=503,
            detail="Le chatbot ne répond pas. Vérifie PostgreSQL, Ollama et le terminal de l’API.",
        ) from None

    return AskResponse(
        answer=result["answer"],
        sources=[Passage(**source) for source in result["sources"]],
    )


class ConversationCreate(BaseModel):
    id: UUID


class ConversationSummary(BaseModel):
    id: UUID
    title: str


class TurnRequest(BaseModel):
    request_id: UUID
    question: str = Field(max_length=4000)


class TurnResponse(AskResponse):
    id: UUID
    question: str
    searches: list[str] = []  # recherches lancées (réécrites) ; vide pour une conversation


class ConversationDetail(ConversationSummary):
    turns: list[TurnResponse]


class SentTurn(TurnResponse):
    title: str  # titre de la conversation après cet échange, pour la barre latérale


@app.exception_handler(conversations.ConversationNotFound)
async def conversation_not_found(request: Request, exc: Exception):
    return JSONResponse(status_code=404, content={"detail": "Conversation not found."})


@app.exception_handler(conversations.ConversationConflict)
async def conversation_conflict(request: Request, exc: Exception):
    return JSONResponse(status_code=409, content={"detail": "The conversation changed. Reload it and retry."})


@app.exception_handler(DatabaseError)
async def conversation_database_error(request: Request, exc: Exception):
    logger.error("Conversation storage unavailable", exc_info=exc)
    return JSONResponse(status_code=503, content={"detail": "Conversation storage is unavailable."})


@app.get("/api/conversations", response_model=list[ConversationSummary])
def list_conversations():
    return conversations.list_conversations(LOCAL_OWNER)


@app.post("/api/conversations", response_model=ConversationSummary)
def create_conversation(request: ConversationCreate):
    return conversations.create_conversation(LOCAL_OWNER, str(request.id))


@app.get("/api/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: UUID):
    return conversations.get_conversation(LOCAL_OWNER, str(conversation_id))


@app.post("/api/conversations/{conversation_id}/messages", response_model=SentTurn)
def send_message(conversation_id: UUID, request: TurnRequest):
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Enter a question.")

    chat_id = str(conversation_id)
    request_id = str(request.request_id)
    chat, history, previous = conversations.prepare_turn(LOCAL_OWNER, chat_id, request_id, question)
    if previous is not None:
        return previous

    try:
        result = pipeline.answer(question, history)
    except Exception:
        logger.exception("RAG query failed")
        raise HTTPException(status_code=503, detail="Lighthouse could not generate a response.") from None

    # Titre : une seule fois, au premier échange documentaire (pas sur « Bonjour »).
    title = None
    if not chat["title_generated"] and result.get("intent") == Intent.QUESTION:
        title = generate_title(question, result["answer"])

    sources = [Passage(**source).model_dump() for source in result["sources"]]
    return conversations.save_turn(
        LOCAL_OWNER, chat_id, request_id, chat["version"], question, result["answer"], sources,
        result["searches"], title,
    )
