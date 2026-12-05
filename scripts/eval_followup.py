#!/usr/bin/env python3
"""
Évalue les questions de suivi : faut-il réécrire le message avec l'historique
avant de chercher ?

Usage :
    python scripts/eval_followup.py
    python scripts/eval_followup.py --model qwen2.5:7b
    python scripts/eval_followup.py --no-save

Trois façons de chercher le dernier message d'une conversation :
    raw          le message tel quel (le comportement d'avant)
    no_searches  réécrit par la compréhension, historique sans les lignes
                 « Searched: » (questions et début des réponses seulement)
    rewritten    réécrit avec l'historique compact complet, comme en production

Métriques :
    Trouvés      cas dont un document attendu est dans le contexte vu par le LLM
    Fuites       changement de sujet dont la recherche reprend l'ancien sujet
    Manqués      messages classés small_talk → aucune recherche
    Latence      appel de compréhension (médiane)
"""
import argparse
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import yaml
from rich.console import Console
from rich.table import Table

from core.config import DEFAULT_DOMAIN, MAX_CONTEXT_LENGTH, TOP_K, UNDERSTANDING_MODEL
from core.memory.history import Exchange, for_understanding
from core.rag.context import build_context
from core.retrieval.search import search
from core.understanding import Intent, understand

console = Console()
ROOT = Path(__file__).parent.parent
DATASET = ROOT / "eval" / "followup" / "conversations.yaml"
RESULTS_DIR = ROOT / "eval" / "results"
MODES = ("raw", "no_searches", "rewritten")


def history_for(item: dict, mode: str) -> list[Exchange]:
    keep_searches = mode == "rewritten"
    return [Exchange(turn["question"], turn["answer"], turn["searches"] if keep_searches else [])
            for turn in item["history"]]


def run(item: dict, mode: str, model: str) -> dict:
    latency, intent = None, Intent.QUESTION.value
    if mode == "raw":
        searches = [item["text"]]
    else:
        start = time.perf_counter()
        plan = understand(item["text"], for_understanding(history_for(item, mode)), model=model)
        latency = time.perf_counter() - start
        intent = plan.intent.value
        searches = plan.search_queries(item["text"]) if plan.intent == Intent.QUESTION else []
    parts = [(query, search(query, TOP_K, DEFAULT_DOMAIN)) for query in searches]
    documents = {p["source"] for p in build_context(parts, MAX_CONTEXT_LENGTH).passages}
    leaked = any(word.lower() in " ".join(searches).lower() for word in item.get("leak", []))
    return {"id": item["id"], "category": item["category"], "searches": searches, "intent": intent,
            "found": bool(documents & set(item["expected_sources"])), "leaked": leaked,
            "latency": latency}


def main() -> None:
    parser = argparse.ArgumentParser(description="Évalue la réécriture des questions de suivi.")
    parser.add_argument("--model", default=UNDERSTANDING_MODEL)
    parser.add_argument("--no-save", action="store_true")
    args = parser.parse_args()

    items = yaml.safe_load(DATASET.read_text(encoding="utf-8"))["conversations"]
    console.print(f"[bold blue]🔬 {DATASET.name}[/bold blue] — {len(items)} conversations · {args.model}\n")
    understand("hello", model=args.model)  # charge le modèle : hors mesure

    rows = {mode: [run(item, mode, args.model) for item in items] for mode in MODES}

    table = Table("id", *MODES, "recherche réécrite")
    mark = lambda row: ("[green]✓[/green]" if row["found"] else "[red]✗[/red]") + \
        (" [yellow]fuite[/yellow]" if row["leaked"] else "")
    for index, item in enumerate(items):
        table.add_row(item["id"], *(mark(rows[mode][index]) for mode in MODES),
                      " | ".join(rows["rewritten"][index]["searches"]) or "[red](aucune)[/red]")
    console.print(table)

    metrics = {}
    for mode in MODES:
        report = {}
        for category in ("followup", "switch"):
            subset = [row for row in rows[mode] if row["category"] == category]
            report[category] = f"{sum(row['found'] for row in subset)}/{len(subset)}"
        latencies = [row["latency"] for row in rows[mode] if row["latency"] is not None]
        report.update({
            "leaks": sum(row["leaked"] for row in rows[mode]),
            "missed_questions": sum(row["intent"] != Intent.QUESTION.value for row in rows[mode]),
            "latency_median_s": round(statistics.median(latencies), 3) if latencies else None,
        })
        metrics[mode] = report
        console.print(f"[bold]{mode:12}[/bold] suivis {report['followup']} · changements {report['switch']} · "
                      f"fuites {report['leaks']} · manqués {report['missed_questions']} · "
                      f"latence {report['latency_median_s']} s")

    if not args.no_save:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        output = RESULTS_DIR / f"{timestamp}_followup_{args.model.replace(':', '-')}.json"
        payload = {"timestamp": timestamp, "model": args.model, "dataset": DATASET.name,
                   "conversations": len(items), "metrics": metrics,
                   "rows": {mode: [{k: v for k, v in row.items() if k != "latency"} for row in rows[mode]]
                            for mode in MODES}}
        output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        console.print(f"\n[dim]résultat sauvegardé → {output.relative_to(ROOT)}[/dim]")


if __name__ == "__main__":
    main()
