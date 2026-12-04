import re
from pathlib import Path
from typing import Optional

# Le scraper écrit l'URL d'origine en tête de fichier : « Source: https://… »
SOURCE_URL_PATTERN = re.compile(r"^Source:\s*(https?://\S+)\s*$", re.MULTILINE)


def extract_source_url(content: str) -> Optional[str]:
    """Retourne l'URL d'origine déclarée dans l'en-tête du document, si présente."""
    match = SOURCE_URL_PATTERN.search(content[:1000])
    return match.group(1) if match else None


def load_markdown_files(directory: Path) -> list[dict]:
    """Charge tous les .md d'un dossier et retourne leur contenu."""
    documents = []
    for filepath in directory.glob("*.md"):
        content = filepath.read_text(encoding="utf-8")
        documents.append({
            "source": filepath.name,
            "url": extract_source_url(content),
            "content": content
        })
    return documents


def load_all_documents(directory: Path) -> list[dict]:
    """Charge tous les documents supportés d'un dossier."""
    documents = []
    supported_extensions = {".md", ".txt", ".rst"}
    
    for filepath in directory.rglob("*"):
        if filepath.suffix.lower() in supported_extensions:
            try:
                content = filepath.read_text(encoding="utf-8")
                documents.append({
                    "source": str(filepath.relative_to(directory)),
                    "content": content
                })
            except Exception as e:
                print(f"Error reading {filepath}: {e}")
    
    return documents
