#!/usr/bin/env python3
"""
Évalue la langue des réponses de conversation (small talk) : la réponse suit-elle
la langue du dernier message, même quand l'historique est dans une autre langue ?

Usage :
    python scripts/eval_small_talk.py
    python scripts/eval_small_talk.py --no-save

La langue de la réponse est reconnue par ses mots outils (le, the, el…) : les
réponses sont courtes et limitées à trois langues, inutile d'ajouter un paquet.
"""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import yaml
from rich.console import Console

from core.memory.history import Exchange, for_understanding
from core.rag.pipeline import RAGPipeline
from core.understanding import detect_language, understand

console = Console()
ROOT = Path(__file__).parent.parent
DATASET = ROOT / "eval" / "small_talk" / "language.yaml"
RESULTS_DIR = ROOT / "eval" / "results"

HISTORIES = {
    "none": [],
    "en": [Exchange("What is ASL-3?", "ASL-3 is a set of security and deployment protections from "
                    "Anthropic's Responsible Scaling Policy [1].", ["What is ASL-3?"])],
    "fr": [Exchange("C'est quoi ASL-3 ?", "ASL-3 est un ensemble de protections de sécurité et de "
                    "déploiement de la Responsible Scaling Policy d'Anthropic [1].", ["C'est quoi ASL-3 ?"])],
}
STOPWORDS = {
    "en": {"the", "you", "your", "to", "and", "is", "are", "a", "anything", "with", "for", "it", "i", "i'm",
           "welcome", "glad", "about", "feel", "free", "have", "can", "any", "more", "questions", "great"},
    "fr": {"le", "la", "les", "de", "des", "vous", "je", "et", "est", "un", "une", "pour", "avec", "à",
           "n'hésitez", "suis", "votre", "plaisir", "si", "sur", "bonne", "merci", "pas", "ou", "au"},
    "es": {"el", "la", "los", "las", "de", "que", "y", "es", "un", "una", "para", "con", "por", "tu",
           "de nada", "estoy", "aquí", "si", "sobre", "preguntas", "gracias", "puedo", "ayudarte"},
}


def language(text: str) -> str:
    words = re.findall(r"[\w'’]+", text.lower())
    scores = {lang: sum(word in vocab for word in words) for lang, vocab in STOPWORDS.items()}
    return max(scores, key=scores.get)


def main() -> None:
    parser = argparse.ArgumentParser(description="Évalue la langue des réponses de conversation.")
    parser.add_argument("--no-save", action="store_true")
    args = parser.parse_args()

    items = yaml.safe_load(DATASET.read_text(encoding="utf-8"))["messages"]
    pipeline = RAGPipeline()
    rows = []
    for item in items:
        history = HISTORIES[item["history"]]
        # Même chemin que le pipeline : classification, puis langue du message seul.
        plan = understand(item["text"], for_understanding(history))
        given = detect_language(item["text"])
        reply = pipeline._small_talk(item["text"], history, given)["answer"]
        detected = language(reply)
        rows.append({**item, "intent": plan.intent.value, "language_given": given,
                     "reply": reply, "detected": detected, "ok": detected == item["expected"]})
        mark = "[green]✓[/green]" if detected == item["expected"] else "[red]✗[/red]"
        console.print(f"{mark} [dim]{item['history']:>4} → {item['expected']} ({detected}, "
                      f"donnée : {given})[/dim]  "
                      f"{item['text']}  [dim]→ {reply}[/dim]")

    switches = [row for row in rows if row["history"] not in ("none", row["expected"])]
    score = sum(row["ok"] for row in rows)
    console.print(f"\n[bold]Bonne langue[/bold] {score}/{len(rows)} · "
                  f"changements de langue {sum(r['ok'] for r in switches)}/{len(switches)}")

    if not args.no_save:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        output = RESULTS_DIR / f"{timestamp}_small_talk_language.json"
        payload = {"timestamp": timestamp, "dataset": DATASET.name, "correct": f"{score}/{len(rows)}",
                   "switches_correct": f"{sum(r['ok'] for r in switches)}/{len(switches)}", "rows": rows}
        output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        console.print(f"[dim]résultat sauvegardé → {output.relative_to(ROOT)}[/dim]")


if __name__ == "__main__":
    main()
