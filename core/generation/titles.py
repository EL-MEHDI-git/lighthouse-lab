"""
Titre de conversation : résumé court du premier échange (question + réponse).

Généré une seule fois, à la première vraie question. En cas d'échec, on garde
le titre provisoire (le premier message) : un titre ne vaut pas une erreur.
"""
import logging
import re
from typing import Optional

from pydantic import BaseModel, Field, ValidationError

from core.config import UNDERSTANDING_MODEL
from core.generation.llm_client import generate_json
from core.generation.prompts import TITLE_SYSTEM_PROMPT, TITLE_USER_PROMPT

logger = logging.getLogger(__name__)

MAX_ANSWER_CHARS = 1500   # le début de la réponse suffit pour nommer le sujet
MAX_TITLE_CHARS = 80


class Title(BaseModel):
    title: str = Field(description="3 to 6 words")


TITLE_SCHEMA = Title.model_json_schema()


def clean_title(raw: str) -> str:
    """Retire guillemets, ponctuation finale et espaces en trop."""
    title = re.sub(r"\s+", " ", raw).strip().strip("\"'«»“”`*").strip()
    title = title.rstrip(".!?:;,").strip()
    if len(title) > MAX_TITLE_CHARS:
        title = title[:MAX_TITLE_CHARS].rsplit(" ", 1)[0]
    return title


def generate_title(question: str, answer: str, model: str = UNDERSTANDING_MODEL) -> Optional[str]:
    """Retourne un titre court, ou None si le modèle échoue."""
    prompt = TITLE_USER_PROMPT.format(question=question, answer=answer[:MAX_ANSWER_CHARS])
    try:
        raw = generate_json(prompt, TITLE_SCHEMA, TITLE_SYSTEM_PROMPT, model)
        title = clean_title(Title.model_validate_json(raw).title)
    except (ValidationError, ValueError) as exc:
        logger.warning("Title output invalid (%s), keeping the first message", exc)
        return None
    except Exception:
        logger.exception("Title generation failed, keeping the first message")
        return None
    return title or None
