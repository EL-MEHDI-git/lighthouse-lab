"""
Pipeline RAG complet: Retrieval-Augmented Generation.
Orchestre la recherche, la génération et la mémoire.
"""
from typing import Iterator, Optional
from core.config import (
    TOP_K,
    MAX_CONTEXT_LENGTH,
    LLM_MODEL,
    DEFAULT_DOMAIN,
    UNDERSTANDING_ENABLED,
    UNDERSTANDING_MODEL,
)
from core.rag.context import build_context
from core.retrieval.search import search
from core.generation.llm_client import generate_response, stream_response
from core.generation.prompts import (
    RAG_PARTS_PROMPT,
    RAG_SYSTEM_PROMPT,
    RAG_USER_PROMPT,
    SMALL_TALK_SYSTEM_PROMPT,
)
from core.memory.conversation import ConversationMemory
from core.memory.history import Exchange, for_answer, for_understanding
from core.understanding import FALLBACK, Intent, detect_language, understand


class RAGPipeline:
    """Pipeline RAG complet pour le questionnement."""
    
    def __init__(
        self,
        model: Optional[str] = LLM_MODEL,
        top_k: int = TOP_K,
        max_context_length: int = MAX_CONTEXT_LENGTH,
        temperature: float = 0.7,
        domain: Optional[str] = DEFAULT_DOMAIN
    ):
        """
        Initialise le pipeline RAG.
        
        Args:
            model: Modèle LLM à utiliser
            top_k: Nombre de chunks à récupérer
            max_context_length: Longueur maximale du contexte
            temperature: Température pour la génération
            domain: Domaine à interroger (None = tous)
        """
        self.model = model
        self.top_k = top_k
        self.max_context_length = max_context_length
        self.temperature = temperature
        self.domain = domain
        self.conversations: dict[str, ConversationMemory] = {}
    
    def get_or_create_conversation(self, session_id: str) -> ConversationMemory:
        """Récupère ou crée une mémoire de conversation."""
        if session_id not in self.conversations:
            self.conversations[session_id] = ConversationMemory(session_id)
        return self.conversations[session_id]
    
    def ask(
        self,
        question: str,
        session_id: str = "default",
        include_history: bool = True
    ) -> dict:
        """
        Pose une question au pipeline RAG.
        
        Args:
            question: Question à poser
            session_id: Identifiant de la session
            include_history: Inclure l'historique dans le contexte
        
        Returns:
            Dictionnaire avec la réponse, le contexte et les sources
        """
        memory = self.get_or_create_conversation(session_id)
        history = []
        if include_history:
            messages = memory.messages
            history = [
                Exchange(asked.content, replied.content, replied.metadata.get("searches", []))
                for asked, replied in zip(messages[::2], messages[1::2])
            ]
        result = self.answer(question, history)
        memory.add_message("user", question)
        memory.add_message("assistant", result["answer"],
                           {"context": result["context"], "searches": result["searches"]})
        return {**result, "session_id": session_id}

    def answer(self, question: str, history: Optional[list[Exchange]] = None) -> dict:
        """
        Génère une réponse complète (CLI, évaluations). Voir _prepare pour les étapes.
        """
        prepared = self._prepare(question, history or [])
        response = generate_response(**prepared["generation"], temperature=self.temperature)
        return {"answer": response, **prepared["result"]}

    def answer_stream(self, question: str, history: Optional[list[Exchange]] = None) -> Iterator[dict]:
        """
        Même réponse qu'answer(), rendue au fil de l'eau pour l'interface :

            {"type": "status", "stage": "understanding"}
            {"type": "plan", "searches": [...], "sources": [...]}   question seulement
            {"type": "status", "stage": "writing"}
            {"type": "token", "text": "..."}                         plusieurs fois
            {"type": "result", "answer": ..., "sources": ..., ...}  à la fin

        Les sources arrivent avant le texte : les citations [n] sont cliquables
        pendant que la réponse s'écrit.
        """
        yield {"type": "status", "stage": "understanding"}
        prepared = self._prepare(question, history or [])
        result = prepared["result"]
        if result["intent"] == Intent.QUESTION:
            yield {"type": "plan", "searches": result["searches"], "sources": result["sources"]}
        yield {"type": "status", "stage": "writing"}
        parts = []
        for text in stream_response(**prepared["generation"], temperature=self.temperature):
            parts.append(text)
            yield {"type": "token", "text": text}
        yield {"type": "result", "answer": "".join(parts), **result}

    def _prepare(self, question: str, history: list[Exchange]) -> dict:
        """
        Tout ce qui précède l'écriture de la réponse :

        1. Compréhension : conversation ou question ? Quelles recherches lancer ?
           Elle lit l'historique compact et réécrit une question de suivi
           (« et ses inconvénients ? ») en recherche autonome.
        2. Conversation → prompt de réponse directe, sans recherche ni sources.
        3. Question → une recherche par sujet, contexte partagé entre les
           recherches, prompt qui demande de citer les documents [n].

        Retourne les arguments du modèle (« generation ») et les métadonnées de
        la réponse (« result »).
        """
        plan = understand(question, for_understanding(history)) if UNDERSTANDING_ENABLED else FALLBACK
        if plan.intent == Intent.SMALL_TALK:
            return self._small_talk(question, history, detect_language(question))

        searches = plan.search_queries(question)
        parts = [(query, search(query, self.top_k, self.domain)) for query in searches]
        context = build_context(parts, self.max_context_length)

        user_prompt = RAG_USER_PROMPT.format(question=question)
        if len(searches) > 1:
            topics = "\n".join(f"{index}. {query}" for index, query in enumerate(searches, start=1))
            user_prompt += RAG_PARTS_PROMPT.format(count=len(searches), topics=topics)
        if history:
            # La génération voit le message d'origine et les réponses entières :
            # la réécriture ne sert qu'à la recherche.
            user_prompt = f"Conversation history:\n{for_answer(history)}\n\n{user_prompt}"

        return {
            "generation": {
                "prompt": user_prompt,
                "system_prompt": RAG_SYSTEM_PROMPT.format(context=context.text),
                "model": self.model,
            },
            # Sources = les passages que le modèle a vus, dans l'ordre des numéros [n].
            "result": {
                "context": context.text,
                "sources": context.passages,
                "searches": searches,
                "intent": Intent.QUESTION,
            },
        }

    def _small_talk(self, message: str, history: list[Exchange], language: Optional[str] = None) -> dict:
        """Prépare la réponse à un message de conversation, sans recherche."""
        # Rôles explicites : sinon le modèle confond qui remercie qui. La langue
        # est donnée explicitement (détectée sur le message seul) : sinon le
        # modèle suivait la langue de l'historique, ou mélangeait deux langues.
        target = language or f'the language of "{message}"'
        prompt = f'The user says: "{message}"\n\nWrite Lighthouse\'s reply in {target}.'
        if history:
            prompt = f"Conversation so far:\n{for_understanding(history)}\n\n{prompt}"
        # Même modèle que la compréhension (déjà chargé) : llama3.2 confondait
        # les rôles et répondait dans la langue de l'historique.
        return {
            "generation": {"prompt": prompt, "system_prompt": SMALL_TALK_SYSTEM_PROMPT, "model": UNDERSTANDING_MODEL},
            "result": {"context": "", "sources": [], "searches": [], "intent": Intent.SMALL_TALK},
        }

    def clear_session(self, session_id: str):
        """Efface l'historique d'une session."""
        if session_id in self.conversations:
            self.conversations[session_id].clear()
    
    def get_session_history(self, session_id: str) -> list[dict]:
        """Retourne l'historique d'une session."""
        if session_id in self.conversations:
            return self.conversations[session_id].get_history()
        return []
