"""
Historique récent d'une conversation, en échanges complets (question + réponse).

Deux lectures du même historique :
- la compréhension reçoit une version compacte : les questions, les recherches
  déjà lancées et le début de chaque réponse. C'est ce qu'il faut pour réécrire
  « et ses inconvénients ? » en une recherche autonome, sans le bruit (ni la
  latence) de réponses de 1 800 caractères ;
- la génération reçoit les réponses en entier, pour poursuivre la conversation
  (« détaille le deuxième point »).

La fenêtre compte des échanges, pas des messages : elle ne commence jamais par
une réponse dont la question a été coupée.
"""
from dataclasses import dataclass, field

from core.config import HISTORY_ANSWER_CHARS, HISTORY_EXCHANGES


@dataclass
class Exchange:
    question: str
    answer: str
    searches: list[str] = field(default_factory=list)  # vide pour une conversation


def _shorten(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " …"


def for_understanding(exchanges: list[Exchange]) -> str:
    lines = []
    for exchange in exchanges[-HISTORY_EXCHANGES:]:
        lines.append(f"User: {exchange.question}")
        if exchange.searches:
            lines.append(f"Searched: {' | '.join(exchange.searches)}")
        lines.append(f"Assistant: {_shorten(exchange.answer, HISTORY_ANSWER_CHARS)}")
    return "\n".join(lines)


def for_answer(exchanges: list[Exchange]) -> str:
    return "\n".join(
        f"User: {exchange.question}\nAssistant: {exchange.answer}"
        for exchange in exchanges[-HISTORY_EXCHANGES:]
    )
