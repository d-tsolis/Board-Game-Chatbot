"""Base game adapter interface."""

from backend.app.schemas import AskResponse
from backend.app.games.base.types import RetrievalPlan, RoutingDecision


class BaseGameAdapter:
    """Base class for game-specific adapters."""
    
    def route(self, question: str) -> RoutingDecision:
        """
        Route a question to determine deck intent and enumeration status.
        
        Performs minimal generic enumeration detection only.
        Game-specific adapters should override this for game-specific routing.
        
        Args:
            question: The user's question
            
        Returns:
            RoutingDecision with deck_slug, deck_intent, and is_enumeration
        """
        # Minimal generic enumeration detection
        question_lower = question.lower()
        enumeration_keywords = ["which", "what", "list", "how many", "all", "total"]
        is_enumeration = any(keyword in question_lower for keyword in enumeration_keywords)
        
        return RoutingDecision(
            deck_slug=None,
            deck_intent=False,
            is_enumeration=is_enumeration
        )
    
    def build_retrieval_plan(
        self,
        question: str,
        top_k: int,
        routing: RoutingDecision,
        game: str,
    ) -> RetrievalPlan:
        """
        Build retrieval plan for generic game.
        
        Default implementation creates a simple embedding-based query plan.
        Game-specific adapters should override this for game-specific strategies.
        
        Args:
            question: The user's question
            top_k: Base number of results to retrieve
            routing: RoutingDecision from route() method
            game: Game identifier
            
        Returns:
            RetrievalPlan specifying queries and ordering preferences
        """
        from backend.app.games.base.types import QuerySpec
        
        return RetrievalPlan(
            queries=[
                QuerySpec(
                    where=None,
                    n_results=top_k,
                    game=game,
                    use_embedding=True,
                )
            ],
            ordering_preference="none",
        )
    
    def post_llm_validate(
        self,
        request,
        response: AskResponse,
        chunks,
        citations,
        routing,
        **kwargs
    ) -> AskResponse | None:
        """
        Optional post-LLM validation hook.
        
        Args:
            request: The AskRequest containing the question and game
            response: The AskResponse from the LLM
            chunks: List of RetrievedChunk objects used for context
            citations: List of Citation objects from retrieval
            routing: RoutingDecision from route() method
            
        Returns:
            AskResponse if validation fails (to override), None otherwise
        """
        return None
    
    def postprocess(self, response: AskResponse, *args, **kwargs) -> AskResponse:
        """
        Post-process the response after LLM generation.
        
        Args:
            response: The AskResponse from the LLM
            
        Returns:
            Processed AskResponse (default returns response as-is)
        """
        return response
    
    def get_prompt_template(self, game: str) -> str:
        """
        Get the prompt template path for this game.
        
        Args:
            game: Game identifier (normalized)
            
        Returns:
            Template path relative to templates directory (e.g., "base/full_prompt.j2")
        """
        return "base/full_prompt.j2"

