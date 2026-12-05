"""
Point d'entrée de la recherche.

Choisit la stratégie (hybride ou dense seule) selon `HYBRID_ENABLED`.
Le contexte envoyé au LLM est assemblé dans core/rag/context.py.

    search(query)  → liste de chunks (une seule requête, une seule fois)
"""
from typing import Optional

from core.config import HYBRID_ENABLED, TOP_K
from core.db.connection import attach_source_urls, get_connection
from core.retrieval.hybrid_search import hybrid_search
from core.retrieval.vector_search import vector_search


def search(query: str, top_k: int = TOP_K, domain: Optional[str] = None) -> list[dict]:
    """Recherche les chunks les plus pertinents (hybride ou dense), avec l'URL de leur document."""
    if HYBRID_ENABLED:
        results = hybrid_search(query, top_k, domain)
    else:
        results = vector_search(query, top_k, domain)

    conn = get_connection()
    try:
        return attach_source_urls(conn, results)
    finally:
        conn.close()
