"""Type definitions for game adapters."""

from dataclasses import dataclass
from typing import List, Literal


@dataclass
class RoutingDecision:
    """Decision about how to route a question."""
    
    deck_slug: str | None
    deck_intent: bool
    is_enumeration: bool


@dataclass
class QuerySpec:
    """Specification for a single retrieval query."""
    
    where: dict | None  # Metadata filter conditions
    n_results: int  # Number of results to retrieve
    game: str  # Game identifier
    use_embedding: bool = True  # Whether to use embedding-based search (False = metadata-only)


@dataclass
class RetrievalPlan:
    """Plan for executing retrieval queries."""
    
    queries: List[QuerySpec]  # List of queries to execute
    ordering_preference: Literal["none"] | str = "none"  # Generic ordering preference (game-specific values handled by adapters)
    deck_slug: str | None = None  # Optional deck slug for deck-matching ordering
    post_filter: dict | None = None  # Optional post-query filtering (e.g., entity_type="card")


@dataclass
class AdapterResult:
    """Optional wrapper for adapter results."""
    
    pass

