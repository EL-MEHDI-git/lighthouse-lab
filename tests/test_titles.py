"""Tests des titres de conversation (core/generation/titles.py)."""
import pytest

from core.generation import titles
from core.generation.titles import MAX_TITLE_CHARS, clean_title, generate_title


@pytest.mark.parametrize("raw, expected", [
    ('"ASL-3 safety level"', "ASL-3 safety level"),
    ("«Le MCP expliqué»", "Le MCP expliqué"),
    ("Contextual retrieval.", "Contextual retrieval"),
    ("  Claude   3.7  Sonnet  ", "Claude 3.7 Sonnet"),
])
def test_clean_title(raw, expected):
    assert clean_title(raw) == expected


def test_long_titles_are_cut_between_words():
    title = clean_title("word " * 40)

    assert len(title) <= MAX_TITLE_CHARS
    assert not title.endswith(" ")


def test_a_failed_generation_keeps_the_provisional_title(monkeypatch):
    def broken_model(*args, **kwargs):
        raise ConnectionError("Ollama is not running")

    monkeypatch.setattr(titles, "generate_json", broken_model)

    assert generate_title("What is MCP?", "MCP is…") is None


def test_a_valid_generation_is_cleaned(monkeypatch):
    monkeypatch.setattr(titles, "generate_json", lambda *args, **kwargs: '{"title": "\\"MCP explained.\\""}')

    assert generate_title("What is MCP?", "MCP is…") == "MCP explained"
