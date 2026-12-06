"""
Tests de l'historique envoyé aux modèles (core/memory/history.py).

`parametrize` exécute le même test avec plusieurs entrées : chaque ligne devient
un test séparé dans le rapport de pytest.
"""
import pytest

from core.config import HISTORY_ANSWER_CHARS, HISTORY_EXCHANGES
from core.memory.history import Exchange, for_answer, for_understanding


def exchanges(count):
    return [Exchange(f"question {i}", f"answer {i}", [f"search {i}"]) for i in range(1, count + 1)]


def test_only_the_last_exchanges_are_kept():
    text = for_understanding(exchanges(HISTORY_EXCHANGES + 2))

    assert "question 1\n" not in text and "question 2\n" not in text
    assert f"question {HISTORY_EXCHANGES + 2}" in text


def test_compact_history_shows_searches_and_shortens_answers():
    long_answer = "word " * 200
    text = for_understanding([Exchange("What is MCP?", long_answer, ["What is the Model Context Protocol?"])])

    assert "Searched: What is the Model Context Protocol?" in text
    answer_line = text.splitlines()[-1]
    assert answer_line.endswith("…")
    assert len(answer_line) <= len("Assistant: ") + HISTORY_ANSWER_CHARS + 2


def test_small_talk_exchanges_have_no_searched_line():
    text = for_understanding([Exchange("merci !", "De rien !", [])])

    assert "Searched" not in text


def test_answer_history_keeps_full_answers():
    long_answer = "word " * 200

    text = for_answer([Exchange("q", long_answer)])

    assert long_answer in text


@pytest.mark.parametrize("count", [0, 1, HISTORY_EXCHANGES, HISTORY_EXCHANGES + 5])
def test_window_never_starts_with_an_answer(count):
    text = for_answer(exchanges(count))

    # Une fenêtre en échanges complets commence toujours par une question.
    assert text == "" or text.startswith("User:")
