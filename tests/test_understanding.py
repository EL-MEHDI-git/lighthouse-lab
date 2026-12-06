"""
Tests de la couche de compréhension (core/understanding/analyzer.py).

Deux sortes de tests ici :
- `search_queries` est de la logique pure : on la teste directement ;
- `classify` et `understand` appellent un LLM. Un test unitaire ne doit pas
  dépendre d'Ollama (lent, non déterministe, parfois éteint). On remplace donc
  l'appel au modèle par une fausse fonction grâce à `monkeypatch`, un outil
  fourni par pytest : le remplacement est annulé automatiquement après le test.
  C'est ce qu'on appelle un « mock » (une doublure).
"""
from core.understanding import analyzer
from core.understanding.analyzer import (
    Classification,
    Intent,
    QueryPlan,
    SearchPlan,
    classify,
    understand,
)


# --- search_queries : logique pure --------------------------------------------

def test_searches_are_cleaned_and_deduplicated():
    plan = QueryPlan(intent=Intent.QUESTION, topics=["MCP"],
                     searches=["  What   is MCP? ", "what is mcp?"])

    assert plan.search_queries("msg") == ["What is MCP?"]


def test_no_search_falls_back_to_the_original_message():
    plan = QueryPlan(intent=Intent.QUESTION)

    assert plan.search_queries("RAG?") == ["RAG?"]


def test_searches_are_capped_at_three():
    topics = ["A", "B", "C", "D"]
    plan = QueryPlan(intent=Intent.QUESTION, topics=topics, searches=[f"What is {t}?" for t in topics])

    assert len(plan.search_queries("msg")) == 3


def test_repair_rule_searches_each_topic_when_the_model_forgot_to_split():
    # Le modèle a nommé deux sujets mais n'a écrit qu'une recherche.
    plan = QueryPlan(intent=Intent.QUESTION, topics=["Claude Opus", "Claude Haiku"],
                     searches=["compare Claude Opus and Claude Haiku"])

    assert plan.search_queries("msg") == ["Claude Opus", "Claude Haiku"]


# --- classify / understand : le LLM est remplacé ------------------------------

def test_classify_falls_back_to_question_when_the_model_fails(monkeypatch):
    # Le faux _ask simule une sortie invalide : il renvoie None.
    monkeypatch.setattr(analyzer, "_ask", lambda *args, **kwargs: None)

    assert classify("hello") == Intent.QUESTION   # repli sûr


def test_small_talk_never_plans_searches(monkeypatch):
    calls = []

    def fake_ask(schema_model, *args, **kwargs):
        calls.append(schema_model)
        return Classification(intent=Intent.SMALL_TALK)

    monkeypatch.setattr(analyzer, "_ask", fake_ask)

    plan = understand("merci !")

    assert plan.intent == Intent.SMALL_TALK
    assert calls == [Classification]   # un seul appel : pas de plan de recherche


def test_a_question_gets_its_search_plan(monkeypatch):
    answers = {
        Classification: Classification(intent=Intent.QUESTION),
        SearchPlan: SearchPlan(topics=["contextual retrieval"],
                               searches=["What are the drawbacks of contextual retrieval?"]),
    }
    monkeypatch.setattr(analyzer, "_ask", lambda schema_model, *args, **kwargs: answers[schema_model])

    plan = understand("and its drawbacks?", "User: What is contextual retrieval?")

    assert plan.search_queries("and its drawbacks?") == ["What are the drawbacks of contextual retrieval?"]


def test_invalid_json_from_the_model_is_handled(monkeypatch):
    # Un niveau plus bas : c'est cette fois le client Ollama qui est remplacé.
    monkeypatch.setattr(analyzer, "generate_json", lambda *args, **kwargs: "not json")

    assert classify("hello") == Intent.QUESTION
