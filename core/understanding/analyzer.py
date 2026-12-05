"""
Couche de compréhension : lit le message (et l'historique récent) et produit
un plan avant toute recherche. Deux appels LLM, chacun avec une seule tâche :

1. Classification (passe 1) : conversation (salutation, remerciement,
   « qui es-tu ? »…) ou vraie question documentaire ?
2. Découpage (passe 2), seulement pour une question : quels sujets, et une
   recherche par sujet (« c'est quoi le MCP et comment Anthropic fait du red
   teaming ? » → 2 recherches).

Un seul appel faisant les deux tâches a été mesuré : le découpage dégradait la
classification (une vraie question restait sans recherche). Deux appels coûtent
~0,7 s de plus par question, mais chaque prompt reste simple et mesurable seul.

Passe suivante : réécrire les questions de suivi à partir de l'historique, dans
la même liste `searches`.

Règle de sûreté : en cas de doute ou d'erreur, le message est traité comme une
question cherchée telle quelle. Le pire cas redevient le comportement d'origine.
"""
import logging
from enum import Enum

from pydantic import BaseModel, Field, ValidationError

from core.config import UNDERSTANDING_MODEL
from core.generation.llm_client import generate_json
from core.generation.prompts import (
    SEARCH_PLAN_SYSTEM_PROMPT,
    UNDERSTANDING_SYSTEM_PROMPT,
    UNDERSTANDING_USER_PROMPT,
)

logger = logging.getLogger(__name__)

MAX_SEARCHES = 3   # au-delà, chaque partie aurait trop peu de place dans le contexte


class Intent(str, Enum):
    SMALL_TALK = "small_talk"   # répondre directement, sans recherche
    QUESTION = "question"       # lancer le pipeline RAG


class Classification(BaseModel):
    intent: Intent


class SearchPlan(BaseModel):
    # L'ordre des champs compte : le modèle les écrit dans cet ordre. Nommer les
    # sujets avant d'écrire les recherches l'aide à découper sur les sujets
    # (« Claude Opus », « Claude Haiku ») et non sur la grammaire de la phrase.
    topics: list[str] = Field(description="The distinct subjects the user asks about, as short names")
    searches: list[str] = Field(description="One self-contained search question per topic")


class QueryPlan(BaseModel):
    intent: Intent
    topics: list[str] = Field(default_factory=list)
    searches: list[str] = Field(default_factory=list)

    def search_queries(self, message: str) -> list[str]:
        """Recherches à lancer : nettoyées, sans doublon, plafonnées.

        Le modèle nomme les sujets de façon fiable mais oublie parfois de
        découper les recherches (2 sujets, 1 recherche) : on cherche alors
        chaque sujet par son nom. Liste vide → le message d'origine, soit le
        comportement d'avant.
        """
        candidates = self.topics if len(self.topics) > max(len(self.searches), 1) else self.searches
        queries, seen = [], set()
        for query in candidates:
            query = " ".join(query.split())
            if query and query.lower() not in seen:
                seen.add(query.lower())
                queries.append(query)
        return queries[:MAX_SEARCHES] or [message]


FALLBACK = QueryPlan(intent=Intent.QUESTION)


def _ask(schema_model: type[BaseModel], system_prompt: str, message: str, history: str, model: str):
    """Un appel structuré : le schéma Pydantic est imposé à la sortie du LLM
    (structured outputs d'Ollama). None si la sortie est invalide ou l'appel échoue."""
    prompt = UNDERSTANDING_USER_PROMPT.format(
        history=history or "(no previous messages)",
        message=message,
    )
    try:
        raw = generate_json(prompt, schema_model.model_json_schema(), system_prompt, model)
        return schema_model.model_validate_json(raw)
    except (ValidationError, ValueError) as exc:
        logger.warning("Understanding output invalid (%s), using the safe default", exc)
    except Exception:
        logger.exception("Understanding call failed, using the safe default")
    return None


def classify(message: str, history: str = "", model: str = UNDERSTANDING_MODEL) -> Intent:
    """Conversation ou question ? En cas d'échec : question."""
    result = _ask(Classification, UNDERSTANDING_SYSTEM_PROMPT, message, history, model)
    return result.intent if result else Intent.QUESTION


def plan_searches(message: str, history: str = "", model: str = UNDERSTANDING_MODEL) -> SearchPlan:
    """Sujets et recherches d'une question. En cas d'échec : aucun (→ message tel quel)."""
    result = _ask(SearchPlan, SEARCH_PLAN_SYSTEM_PROMPT, message, history, model)
    return result or SearchPlan(topics=[], searches=[])


def understand(message: str, history: str = "", model: str = UNDERSTANDING_MODEL) -> QueryPlan:
    """Analyse un message utilisateur et retourne le plan à exécuter."""
    if classify(message, history, model) == Intent.SMALL_TALK:
        return QueryPlan(intent=Intent.SMALL_TALK)
    plan = plan_searches(message, history, model)
    return QueryPlan(intent=Intent.QUESTION, topics=plan.topics, searches=plan.searches)
