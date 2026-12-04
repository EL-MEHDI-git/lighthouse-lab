#!/usr/bin/env python3
"""
Évalue les titres de conversation sur des premiers échanges réels.

Usage :
    python scripts/eval_titles.py            # modèle de config
    python scripts/eval_titles.py --model qwen2.5:7b
    python scripts/eval_titles.py --no-save

Pour chaque question : le pipeline produit la vraie réponse, puis on génère le
titre à partir de la question et de cette réponse, comme le fait l'API.

Vérifications automatiques :
    Longueur   entre 2 et 8 mots (la consigne demande 3 à 6)
    Échecs     titre absent → l'API garde le premier message
    Latence    temps de génération du titre seul (médiane, max)
La pertinence et la langue se lisent dans le tableau.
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
from core.generation.titles import generate_title
from core.rag.pipeline import RAGPipeline

console = Console()
ROOT = Path(__file__).parent.parent
DATASET = ROOT / "eval" / "titles" / "first_questions.yaml"
RESULTS_DIR = ROOT / "eval" / "results"


def main() -> None:
    parser = argparse.ArgumentParser(description="Évalue les titres de conversation.")
    parser.add_argument("--model", default=UNDERSTANDING_MODEL)
    parser.add_argument("--no-save", action="store_true")
    args = parser.parse_args()

    questions = yaml.safe_load(DATASET.read_text(encoding="utf-8"))["questions"]
    console.print(f"[bold blue]🔬 {DATASET.name}[/bold blue] — {len(questions)} questions · {args.model}\n")

    pipeline = RAGPipeline()
    generate_title("hello", "hello", model=args.model)  # charge le modèle : hors mesure

    rows, latencies = [], []
    for item in questions:
        answer = pipeline.answer(item["text"])["answer"]
        start = time.perf_counter()
        title = generate_title(item["text"], answer, model=args.model)
        latencies.append(time.perf_counter() - start)
        words = len(title.split()) if title else 0
        rows.append({**item, "title": title, "words": words, "length_ok": 2 <= words <= 8})

    metrics = {
        "failures": sum(1 for row in rows if row["title"] is None),
        "length_ok": f"{sum(row['length_ok'] for row in rows)}/{len(rows)}",
        "latency_median_s": round(statistics.median(latencies), 3),
        "latency_max_s": round(max(latencies), 3),
        "titles": [{"question": r["text"], "lang": r["lang"], "title": r["title"]} for r in rows],
    }

    table = Table("Question", "Langue", "Titre", "Mots")
    for row in rows:
        style = "" if row["length_ok"] else "red"
        table.add_row(row["text"], row["lang"], row["title"] or "[red]— (échec)[/red]", f"[{style}]{row['words']}[/]" if style else str(row["words"]))
    console.print(table)
    console.print(f"Échecs : {metrics['failures']} · longueur correcte : {metrics['length_ok']} · "
                  f"latence médiane / max : {metrics['latency_median_s']} s / {metrics['latency_max_s']} s")

    if not args.no_save:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        output = RESULTS_DIR / f"{timestamp}_titles_{args.model.replace(':', '-')}.json"
        payload = {"timestamp": timestamp, "model": args.model, "dataset": DATASET.name,
                   "questions": len(rows), **metrics}
        output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        console.print(f"\n[dim]résultat sauvegardé → {output.relative_to(ROOT)}[/dim]")


if __name__ == "__main__":
    main()
