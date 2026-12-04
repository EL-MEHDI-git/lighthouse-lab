"""
Pipeline RAG complet: Retrieval-Augmented Generation.
Orchestre la recherche, la génération et la mémoire.
"""
from typing import Optional
from core.config import (
    TOP_K,
    MAX_CONTEXT_LENGTH,
    LLM_MODEL,
    DEFAULT_DOMAIN,
    UNDERSTANDING_ENABLED,
    UNDERSTANDING_MODEL,
)
from core.retrieval.search import search, build_context
from core.generation.llm_client import generate_response
from core.generation.prompts import RAG_SYSTEM_PROMPT, RAG_USER_PROMPT, SMALL_TALK_SYSTEM_PROMPT
from core.memory.conversation import ConversationMemory
from core.understanding import Intent, understand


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
        history = memory.get_context_string(max_messages=5) if include_history else ""
        result = self.answer(question, history)
        memory.add_message("user", question)
        memory.add_message("assistant", result["answer"], {"context": result["context"]})
        return {**result, "session_id": session_id}

    def answer(self, question: str, history: str = "") -> dict:
        """
        Génère une réponse à partir de la question et d'un historique fourni.

        1. Compréhension : conversation ou question documentaire ?
        2. Conversation → réponse directe, sans recherche ni sources.
        3. Question → recherche hybride, contexte, génération.
        """
        if UNDERSTANDING_ENABLED and understand(question, history).intent == Intent.SMALL_TALK:
            return self._small_talk(question, history)

        results = search(question, self.top_k, self.domain)
        context = build_context(results, self.max_context_length)
        user_prompt = RAG_USER_PROMPT.format(question=question)
        if history:
            user_prompt = f"Conversation history:\n{history}\n\n{user_prompt}"

        response = generate_response(
            prompt=user_prompt,
            system_prompt=RAG_SYSTEM_PROMPT.format(context=context),
            model=self.model,
            temperature=self.temperature,
        )
        return {"answer": response, "context": context, "sources": results, "intent": Intent.QUESTION}

    def _small_talk(self, message: str, history: str) -> dict:
        """Répond à un message de conversation sans lancer la recherche."""
        # Rôles explicites : sinon le modèle confond qui remercie qui.
        prompt = f'The user says: "{message}"\n\nWrite Lighthouse\'s reply.'
        if history:
            prompt = f"Conversation so far:\n{history}\n\n{prompt}"
        # Même modèle que la compréhension (déjà chargé) : llama3.2 confondait
        # les rôles et répondait dans la langue de l'historique.
        response = generate_response(
            prompt=prompt,
            system_prompt=SMALL_TALK_SYSTEM_PROMPT,
            model=UNDERSTANDING_MODEL,
            temperature=self.temperature,
        )
        return {"answer": response, "context": "", "sources": [], "intent": Intent.SMALL_TALK}

    def clear_session(self, session_id: str):
        """Efface l'historique d'une session."""
        if session_id in self.conversations:
            self.conversations[session_id].clear()
    
    def get_session_history(self, session_id: str) -> list[dict]:
        """Retourne l'historique d'une session."""
        if session_id in self.conversations:
            return self.conversations[session_id].get_history()
        return []
