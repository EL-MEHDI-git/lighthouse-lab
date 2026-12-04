"""
Couche de compréhension : un appel LLM lit le message (et l'historique récent)
et produit un plan avant toute recherche.

Passe 1 (actuelle) : distinguer la conversation (salutation, remerciement,
« qui es-tu ? »…) d'une vraie question documentaire.
Passes suivantes : décomposer les questions composées, réécrire les questions
de suivi à partir de l'historique — en enrichissant le même `QueryPlan`.

Règle de sûreté : en cas de doute ou d'erreur, on traite le message comme une
question. Le pire cas redevient alors le comportement d'origine (une recherche
inutile), jamais une vraie question restée sans recherche.
"""
import logging
from enum import Enum

from pydantic import BaseModel, ValidationError

from core.config import UNDERSTANDING_MODEL
from core.generation.llm_client import generate_json
from core.generation.prompts import UNDERSTANDING_SYSTEM_PROMPT, UNDERSTANDING_USER_PROMPT

logger = logging.getLogger(__name__)


class Intent(str, Enum):
    SMALL_TALK = "small_talk"   # répondre directement, sans recherche
    QUESTION = "question"       # lancer le pipeline RAG


class QueryPlan(BaseModel):
    intent: Intent


# Schéma imposé à la sortie du LLM (structured outputs d'Ollama).
PLAN_SCHEMA = QueryPlan.model_json_schema()

FALLBACK = QueryPlan(intent=Intent.QUESTION)


def understand(message: str, history: str = "", model: str = UNDERSTANDING_MODEL) -> QueryPlan:
    """Analyse un message utilisateur et retourne le plan à exécuter."""
    prompt = UNDERSTANDING_USER_PROMPT.format(
        history=history or "(no previous messages)",
        message=message,
    )
    try:
        raw = generate_json(prompt, PLAN_SCHEMA, UNDERSTANDING_SYSTEM_PROMPT, model)
        return QueryPlan.model_validate_json(raw)
    except (ValidationError, ValueError) as exc:
        logger.warning("Understanding output invalid (%s), treating as a question", exc)
    except Exception:
        logger.exception("Understanding call failed, treating as a question")
    return FALLBACK
