"""
Tests du contexte numéroté (core/rag/context.py).

Un test unitaire suit toujours le même schéma :
    1. préparer une entrée connue          (Arrange)
    2. appeler la fonction                  (Act)
    3. vérifier la sortie avec `assert`     (Assert)
Ici aucune base ni aucun modèle : build_context est une fonction pure, on lui
donne des passages écrits à la main.
"""
from core.rag.context import build_context


def passage(id, source, content="text"):
    """Un passage comme ceux que renvoie la recherche."""
    return {"id": id, "source": source, "content": content}


def test_documents_are_numbered_in_order_of_first_appearance():
    parts = [("q", [passage(1, "a.md"), passage(2, "b.md"), passage(3, "a.md")])]

    context = build_context(parts, budget=10_000)

    # Les deux passages de a.md partagent le numéro [1] ; b.md est [2].
    assert context.text.count("[1] a.md") == 2
    assert "[2] b.md" in context.text
    assert [p["id"] for p in context.passages] == [1, 2, 3]


def test_a_passage_found_by_two_searches_appears_once():
    shared = passage(7, "mcp.md")
    parts = [("MCP?", [shared]), ("red teaming?", [shared, passage(8, "red.md")])]

    context = build_context(parts, budget=10_000)

    assert [p["id"] for p in context.passages] == [7, 8]
    assert context.text.count("mcp.md") == 1


def test_numbers_continue_across_searches():
    parts = [("first", [passage(1, "a.md")]), ("second", [passage(2, "b.md")])]

    context = build_context(parts, budget=10_000)

    assert "[2] b.md" in context.text


def test_each_search_has_its_own_budget():
    long_text = "x" * 60
    parts = [
        ("first", [passage(1, "a.md", long_text), passage(2, "a.md", long_text)]),
        ("second", [passage(3, "b.md", long_text)]),
    ]

    # Un bloc fait ~70 caractères : un seul tient dans 100 par recherche.
    context = build_context(parts, budget=100)

    # La 1re recherche garde un passage, et ne prive pas la 2e de sa place.
    assert [p["id"] for p in context.passages] == [1, 3]


def test_several_searches_get_one_section_each():
    parts = [("What is MCP?", [passage(1, "a.md")]), ("Red teaming?", [])]

    context = build_context(parts, budget=10_000)

    assert "### Search 1: What is MCP?" in context.text
    assert "### Search 2: Red teaming?" in context.text
    assert "(no relevant passage found)" in context.text


def test_a_single_search_has_no_section_header():
    context = build_context([("q", [passage(1, "a.md")])], budget=10_000)

    assert "### Search" not in context.text
