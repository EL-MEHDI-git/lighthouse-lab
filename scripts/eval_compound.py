#!/usr/bin/env python3
"""
Évalue les questions composées : une recherche pour toute la phrase, ou une
recherche par sujet ?

Usage :
    python scripts/eval_compound.py                               # retrieval seul
    python scripts/eval_compound.py --answers llama3.2,qwen2.5:7b # + réponses
    python scripts/eval_compound.py --no-save

Retrieval — pour chaque partie d'une question composée, au moins un document
attendu figure-t-il dans les passages que le LLM voit vraiment ?
    single   une recherche avec la phrase entière, contexte de 4000 caractères
    split    une recherche par sujet (couche de compréhension), contexte partagé
    Parties couvertes    parties dont un document attendu est dans le contexte
    Questions complètes  questions dont toutes les parties sont couvertes

Réponses (--answers) — mode split, un modèle de génération après l'autre :
    Citations valides    les [n] du texte renvoient à un document du contexte
    Parties citées       la réponse cite un document attendu pour cette partie
    Latence              réponse complète (compréhension + recherches + génération)
Le texte des réponses est sauvegardé pour être lu : la justesse se lit, elle
ne se calcule pas ici.
"""
import argparse
import json
import re
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import yaml
from rich.console import Console
from rich.table import Table

from core.config import DEFAULT_DOMAIN, MAX_CONTEXT_LENGTH, TOP_K
from core.rag.context import build_context
from core.rag.pipeline import RAGPipeline
from core.retrieval.search import search
from core.understanding import understand

console = Console()
ROOT = Path(__file__).parent.parent
DATASET = ROOT / "eval" / "compound" / "questions.yaml"
RESULTS_DIR = ROOT / "eval" / "results"
CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def documents(passages: list[dict]) -> list[str]:
    """Documents dans l'ordre de leurs numéros de citation [1], [2]…"""
    return list(dict.fromkeys(p["source"] for p in passages))


def covered(parts: list[dict], seen: set[str]) -> list[bool]:
    return [bool(seen & set(part["expected_sources"])) for part in parts]


def retrieve(item: dict, mode: str) -> tuple[list[str], list[dict]]:
    """Recherches lancées et passages placés dans le contexte."""
    if mode == "single":
        searches = [item["text"]]
    else:
        searches = understand(item["text"]).search_queries(item["text"])
    parts = [(query, search(query, TOP_K, DEFAULT_DOMAIN)) for query in searches]
    return searches, build_context(parts, MAX_CONTEXT_LENGTH).passages


def cited_numbers(answer: str) -> list[int]:
    return [int(n) for group in CITATION.findall(answer) for n in group.split(",")]


def evaluate_retrieval(questions: list[dict]) -> dict:
    report = {}
    for mode in ("single", "split"):
        rows = []
        for item in questions:
            searches, passages = retrieve(item, mode)
            ok = covered(item["parts"], set(documents(passages)))
            rows.append({"id": item["id"], "searches": searches, "parts_covered": ok,
                         "documents": documents(passages)})
        parts = [ok for row in rows for ok in row["parts_covered"]]
        report[mode] = {
            "parts_covered": f"{sum(parts)}/{len(parts)}",
            "parts_covered_rate": round(sum(parts) / len(parts), 3),
            "complete_questions": sum(all(row["parts_covered"]) for row in rows),
            "rows": rows,
        }

    table = Table("id", "single", "split", "recherches (split)")
    for single, split in zip(report["single"]["rows"], report["split"]["rows"]):
        mark = lambda oks: " ".join("[green]✓[/green]" if ok else "[red]✗[/red]" for ok in oks)
        table.add_row(single["id"], mark(single["parts_covered"]), mark(split["parts_covered"]),
                      " | ".join(split["searches"]))
    console.print(table)
    for mode in ("single", "split"):
        console.print(f"[bold]{mode:6}[/bold] parties couvertes {report[mode]['parts_covered']} · "
                      f"questions complètes {report[mode]['complete_questions']}/{len(questions)}")
    return report


def evaluate_answers(questions: list[dict], model: str) -> dict:
    pipeline = RAGPipeline(model=model)
    pipeline.answer("hello")  # charge les modèles : hors mesure
    rows, latencies = [], []
    for item in questions:
        start = time.perf_counter()
        result = pipeline.answer(item["text"])
        latencies.append(time.perf_counter() - start)
        docs = documents(result["sources"])
        numbers = cited_numbers(result["answer"])
        valid = [n for n in numbers if 1 <= n <= len(docs)]
        cited_docs = {docs[n - 1] for n in valid}
        rows.append({
            "id": item["id"], "question": item["text"], "searches": result["searches"],
            "invalid_citations": len(numbers) - len(valid), "citations": len(numbers),
            "parts_cited": covered(item["parts"], cited_docs),
            "documents": docs, "answer": result["answer"],
        })
    parts = [ok for row in rows for ok in row["parts_cited"]]
    citations = sum(row["citations"] for row in rows)
    metrics = {
        "model": model,
        "valid_citations": f"{citations - sum(r['invalid_citations'] for r in rows)}/{citations}",
        "answers_without_citation": sum(1 for r in rows if r["citations"] == 0),
        "parts_cited": f"{sum(parts)}/{len(parts)}",
        "latency_median_s": round(statistics.median(latencies), 2),
        "latency_max_s": round(max(latencies), 2),
        "rows": rows,
    }
    console.print(f"[bold]{model}[/bold] citations valides {metrics['valid_citations']} · "
                  f"réponses sans citation {metrics['answers_without_citation']} · "
                  f"parties citées {metrics['parts_cited']} · "
                  f"latence médiane / max {metrics['latency_median_s']} s / {metrics['latency_max_s']} s")
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Évalue les questions composées.")
    parser.add_argument("--answers", help="modèles de génération à comparer, séparés par des virgules")
    parser.add_argument("--no-save", action="store_true")
    args = parser.parse_args()

    questions = yaml.safe_load(DATASET.read_text(encoding="utf-8"))["questions"]
    console.print(f"[bold blue]🔬 {DATASET.name}[/bold blue] — {len(questions)} questions composées\n")

    payload = {"dataset": DATASET.name, "questions": len(questions),
               "retrieval": evaluate_retrieval(questions)}
    if args.answers:
        console.print()
        payload["answers"] = [evaluate_answers(questions, model) for model in args.answers.split(",")]

    if not args.no_save:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        output = RESULTS_DIR / f"{timestamp}_compound.json"
        output.write_text(json.dumps({"timestamp": timestamp, **payload}, indent=2, ensure_ascii=False),
                          encoding="utf-8")
        console.print(f"\n[dim]résultat sauvegardé → {output.relative_to(ROOT)}[/dim]")


if __name__ == "__main__":
    main()
