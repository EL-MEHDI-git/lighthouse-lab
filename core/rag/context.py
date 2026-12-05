"""
Contexte envoyé au LLM : les passages retrouvés, regroupés par recherche,
chaque document portant un numéro de citation [n].

    [1] news_model-context-protocol.md      ← même numéro pour tous les passages
    <passage>                                  d'un document
    [2] research_frontier-red-team.md
    <passage>

Un passage déjà placé par une recherche précédente n'est pas répété.
Les numéros suivent l'ordre de première apparition des documents. L'interface
regroupe les passages par document dans le même ordre : le [2] du texte est
donc le 2e lien de la liste « Sources ».
"""
from dataclasses import dataclass, field

from core.config import MAX_CONTEXT_LENGTH


@dataclass
class Context:
    text: str
    passages: list[dict] = field(default_factory=list)   # ceux que le LLM a vus, dans l'ordre


def build_context(parts: list[tuple[str, list[dict]]], budget: int = MAX_CONTEXT_LENGTH) -> Context:
    """Assemble le contexte à partir de [(recherche, passages classés), …].

    Chaque recherche a son propre budget : un sujet ne peut pas évincer les
    autres, et chacun reçoit autant de place qu'une question simple.
    """
    numbers: dict[str, int] = {}          # document → numéro de citation
    seen: set[int] = set()                # passages déjà placés par une autre recherche
    sections, kept = [], []

    for index, (query, results) in enumerate(parts, start=1):
        blocks, used = [], 0
        for passage in results:
            if passage["id"] in seen:
                continue
            source = passage.get("source") or f"passage-{passage['id']}"
            number = numbers.get(source, len(numbers) + 1)
            block = f"[{number}] {source}\n{passage['content']}"
            if used + len(block) > budget:
                break
            numbers.setdefault(source, number)
            seen.add(passage["id"])
            blocks.append(block)
            kept.append(passage)
            used += len(block)

        body = "\n\n".join(blocks) or "(no relevant passage found)"
        sections.append(f"### Search {index}: {query}\n\n{body}" if len(parts) > 1 else body)

    return Context(text="\n\n---\n\n".join(sections), passages=kept)
