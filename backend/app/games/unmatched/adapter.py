"""Unmatched game adapter implementation."""

from typing import List

from backend.app.schemas import AskRequest, AskResponse, Citation
from backend.app.games.base.adapter import BaseGameAdapter
from backend.app.games.base.types import RetrievalPlan, RoutingDecision
from backend.app.games.unmatched.guardrails import unmatched_deck_scope_guardrail
from backend.app.games.unmatched.routing import (
    detect_deck_slug,
    has_deck_intent,
    is_enumeration_question,
)
from backend.app.games.unmatched.retrieval import build_retrieval_plan
from backend.app.games.unmatched.postprocess import unmatched_apply_totals_postprocess
from backend.app.storage.vector_store import RetrievedChunk
from backend.app.utils import normalize_game_id


class UnmatchedAdapter(BaseGameAdapter):
    """Adapter for Unmatched game-specific logic."""
    
    def route(self, question: str) -> RoutingDecision:
        """
        Route a question for Unmatched game.
        
        Uses Unmatched routing helpers to detect deck slug, deck intent, and enumeration.
        
        Args:
            question: The user's question
            
        Returns:
            RoutingDecision with deck_slug, deck_intent, and is_enumeration
        """
        deck_slug = detect_deck_slug(question)
        is_enumeration = is_enumeration_question(question)
        
        # Compute deck intent
        # For Unmatched, use metadata enumeration when we have deck slug and enumeration
        use_metadata_enumeration = deck_slug and is_enumeration
        deck_intent = has_deck_intent(
            question, use_metadata_enumeration=use_metadata_enumeration
        )
        
        return RoutingDecision(
            deck_slug=deck_slug,
            deck_intent=deck_intent,
            is_enumeration=is_enumeration,
        )
    
    def build_retrieval_plan(
        self,
        question: str,
        top_k: int,
        routing: RoutingDecision,
        game: str = "unmatched",
    ) -> RetrievalPlan:
        """
        Build retrieval plan for Unmatched game.
        
        Chooses retrieval strategy based on routing:
        - Metadata enumeration for deck enumeration questions
        - PDF-heavy plan for rules/FAQ questions
        - Mixed plan for ambiguous questions
        
        Args:
            question: The user's question
            top_k: Base number of results to retrieve
            routing: RoutingDecision from route() method
            game: Game identifier (defaults to "unmatched")
            
        Returns:
            RetrievalPlan specifying queries and ordering preferences
        """
        return build_retrieval_plan(
            question=question,
            top_k=top_k,
            routing=routing,
            game=game,
        )
    
    def post_llm_validate(
        self,
        request: AskRequest,
        response: AskResponse,
        chunks: List[RetrievedChunk],
        citations: List[Citation],
        routing: RoutingDecision,
        **kwargs
    ) -> AskResponse | None:
        """
        Post-LLM validation hook for Unmatched game.
        
        Applies deck-scope guardrail to ensure cited chunks match requested deck.
        
        Args:
            request: The AskRequest containing the question and game
            response: The AskResponse from the LLM
            chunks: List of RetrievedChunk objects used for context
            citations: List of Citation objects from retrieval
            routing: RoutingDecision from route() method
            **kwargs: Additional arguments (ignored)
            
        Returns:
            AskResponse if validation fails (to override), None otherwise
        """
        normalized_game = normalize_game_id(request.game)
        return unmatched_deck_scope_guardrail(
            request_question=request.question,
            normalized_game=normalized_game,
            response=response,
            chunks=chunks,
        )
    
    def postprocess(
        self,
        question: str,
        response: AskResponse,
        chunks: List[RetrievedChunk],
        citations: List[Citation],
        routing: RoutingDecision,
        detect_totals_intent_func,
        is_idont_know_response_func,
    ) -> AskResponse:
        """
        Post-process the response after LLM generation.
        
        Applies Unmatched-specific totals post-processing for deck-wide totals questions.
        
        Args:
            question: The user's question
            response: The AskResponse from the LLM
            chunks: List of RetrievedChunk objects used for context
            citations: List of Citation objects from retrieval
            routing: RoutingDecision from route() method
            detect_totals_intent_func: Function to detect totals intent (from core)
            is_idont_know_response_func: Function to check if response is "I don't know" (from core)
            
        Returns:
            Processed AskResponse with totals appended if applicable
        """
        return unmatched_apply_totals_postprocess(
            question=question,
            response=response,
            chunks=chunks,
            citations=citations,
            routing=routing,
            detect_totals_intent_func=detect_totals_intent_func,
            is_idont_know_response_func=is_idont_know_response_func,
        )
    
    def get_prompt_template(self, game: str) -> str:
        """
        Get the prompt template path for Unmatched game.
        
        Args:
            game: Game identifier (normalized, should be "unmatched")
            
        Returns:
            Template path relative to templates directory: "unmatched/full_prompt.j2"
        """
        return "unmatched/full_prompt.j2"

