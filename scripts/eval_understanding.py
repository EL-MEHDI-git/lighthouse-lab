#!/usr/bin/env python3
"""
Évalue la couche de compréhension sur des messages étiquetés.

Usage :
    python scripts/eval_understanding.py                      # modèle de config
    python scripts/eval_understanding.py --model qwen2.5:7b
    python scripts/eval_understanding.py --no-save

Métriques :
    Exactitude          part des messages bien classés
    Questions manquées  questions classées small_talk → aucune recherche.
                        C'est l'erreur coûteuse : elle doit rester à 0.
    Recherches inutiles small_talk classés question → une recherche de trop,
                        soit le comportement d'avant cette couche.
    Découpage           questions recevant le bon nombre de recherches
                        (trop : un sujet éclaté ; trop peu : un sujet oublié)
    Latence             temps de l'appel de compréhension (médiane, max)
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

from core.config import UNDERSTANDING_MODEL
from core.understanding import understand

console = Console()
ROOT = Path(__file__).parent.parent
DATASET = ROOT / "eval" / "understanding" / "intents.yaml"
RESULTS_DIR = ROOT / "eval" / "results"


def main() -> None:
    parser = argparse.ArgumentParser(description="Évalue la classification des messages.")
    parser.add_argument("--model", default=UNDERSTANDING_MODEL)
    parser.add_argument("--no-save", action="store_true")
    args = parser.parse_args()

    messages = yaml.safe_load(DATASET.read_text(encoding="utf-8"))["messages"]
    console.print(f"[bold blue]🔬 {DATASET.name}[/bold blue] — {len(messages)} messages · {args.model}\n")

    understand("hello", model=args.model)  # charge le modèle : hors mesure

    rows, latencies = [], []
    for item in messages:
        start = time.perf_counter()
        plan = understand(item["text"], item.get("history", ""), model=args.model)
        latencies.append(time.perf_counter() - start)
        rows.append({**item, "predicted": plan.intent.value, "queries": plan.search_queries(item["text"])})

    errors = [row for row in rows if row["predicted"] != row["intent"]]
    missed = [row for row in errors if row["intent"] == "question"]
    useless = [row for row in errors if row["intent"] == "small_talk"]
    by_category: dict[str, list[bool]] = {}
    for row in rows:
        by_category.setdefault(row["category"], []).append(row["predicted"] == row["intent"])

    # Découpage : seulement sur les questions reconnues comme telles.
    split_rows = [row for row in rows if row["intent"] == row["predicted"] == "question"]
    split_errors = [row for row in split_rows if len(row["queries"]) != row.get("searches", 1)]

    metrics = {
        "accuracy": round(1 - len(errors) / len(rows), 3),
        "missed_questions": len(missed),
        "useless_searches": len(useless),
        "latency_median_s": round(statistics.median(latencies), 3),
        "latency_max_s": round(max(latencies), 3),
        "by_category": {name: f"{sum(ok)}/{len(ok)}" for name, ok in by_category.items()},
        "errors": [{"text": r["text"], "expected": r["intent"], "predicted": r["predicted"]} for r in errors],
        "split_accuracy": round(1 - len(split_errors) / len(split_rows), 3),
        "over_split": sum(1 for r in split_errors if len(r["queries"]) > r.get("searches", 1)),
        "under_split": sum(1 for r in split_errors if len(r["queries"]) < r.get("searches", 1)),
        "split_errors": [{"text": r["text"], "expected": r.get("searches", 1), "searches": r["queries"]}
                         for r in split_errors],
    }

    table = Table(show_header=False)
    table.add_row("Exactitude", f"{metrics['accuracy']:.0%} ({len(rows) - len(errors)}/{len(rows)})")
    table.add_row("Questions manquées", f"[{'red' if missed else 'green'}]{len(missed)}[/]")
    table.add_row("Recherches inutiles", str(len(useless)))
    table.add_row("Découpage correct", f"{metrics['split_accuracy']:.0%} ({len(split_rows) - len(split_errors)}/{len(split_rows)})")
    table.add_row("  trop découpées / pas assez", f"{metrics['over_split']} / {metrics['under_split']}")
    table.add_row("Latence médiane / max", f"{metrics['latency_median_s']} s / {metrics['latency_max_s']} s")
    for name, score in metrics["by_category"].items():
        table.add_row(f"  {name}", score)
    console.print(table)
    for error in metrics["errors"]:
        console.print(f"  ✗ [dim]{error['expected']} → {error['predicted']}[/dim]  {error['text']}")
    for error in metrics["split_errors"]:
        console.print(f"  ✗ [dim]{error['expected']} recherche(s) attendue(s) → {len(error['searches'])}[/dim]  "
                      f"{error['text']}  [dim]{error['searches']}[/dim]")

    if not args.no_save:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        output = RESULTS_DIR / f"{timestamp}_understanding_{args.model.replace(':', '-')}.json"
        payload = {"timestamp": timestamp, "model": args.model, "dataset": DATASET.name,
                   "messages": len(rows), **metrics}
        output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        console.print(f"\n[dim]résultat sauvegardé → {output.relative_to(ROOT)}[/dim]")


if __name__ == "__main__":
    main()
