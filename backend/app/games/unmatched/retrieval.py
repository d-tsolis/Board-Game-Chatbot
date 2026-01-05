"""Unmatched-specific retrieval plan building."""

import json
import logging
from typing import List

from backend.app.games.base.types import QuerySpec, RetrievalPlan, RoutingDecision

logger = logging.getLogger(__name__)


def build_retrieval_plan(
    question: str,
    top_k: int,
    routing: RoutingDecision,
    game: str = "unmatched",
) -> RetrievalPlan:
    """
    Build a retrieval plan for Unmatched game queries.
    
    Chooses retrieval strategy based on routing decision:
    - Metadata enumeration for deck enumeration questions
    - PDF-heavy plan for rules/FAQ questions
    - Mixed plan for ambiguous questions
    
    Args:
        question: The user's question
        top_k: Base number of results to retrieve
        routing: RoutingDecision from adapter.route()
        game: Game identifier (defaults to "unmatched")
        
    Returns:
        RetrievalPlan specifying queries and ordering preferences
    """
    requested_deck_slug = routing.deck_slug
    is_enumeration = routing.is_enumeration
    deck_intent = routing.deck_intent
    
    # Special handling for Unmatched deck-scoped enumeration queries
    # Use metadata-based retrieval instead of similarity search
    use_metadata_enumeration = requested_deck_slug and is_enumeration
    
    if use_metadata_enumeration:
        # Metadata enumeration plan: query UMDB by metadata only
        logger.info(
            f"[RETRIEVAL_PLAN] Metadata enumeration: game={game!r}, "
            f"deck_slug={requested_deck_slug!r}, is_enumeration={is_enumeration}"
        )
        
        return RetrievalPlan(
            queries=[
                QuerySpec(
                    where={"source_type": "umdb"},  # Single condition only (Chroma limitation)
                    n_results=1000,  # Large enough to get all cards
                    game=game,
                    use_embedding=False,  # Metadata-only query
                )
            ],
            ordering_preference="none",  # Will be filtered in post-processing
            deck_slug=requested_deck_slug,
            post_filter={
                "entity_type": "card",
                "deck_slugs": requested_deck_slug,  # Filter to specific deck
            },
        )
    
    # Standard retrieval plans
    queries = []
    
    # Determine query size based on routing
    if requested_deck_slug and deck_intent:
        # Deck-scoped: query with max(top_k, 250)
        query_n_results = max(top_k, 250)
        ordering_preference = "deck_match_first"
    elif is_enumeration:
        # Enumeration: query with max(top_k, 120)
        query_n_results = max(top_k, 120)
        ordering_preference = "prefer_umdb"
    else:
        # Default behavior
        query_n_results = top_k
        ordering_preference = "none"
    
    # Single embedding-based query
    queries.append(
        QuerySpec(
            where=None,  # No metadata filter
            n_results=query_n_results,
            game=game,
            use_embedding=True,
        )
    )
    
    return RetrievalPlan(
        queries=queries,
        ordering_preference=ordering_preference,
        deck_slug=requested_deck_slug if (requested_deck_slug and deck_intent) else None,
    )


def apply_post_filter(
    chunks: List,
    post_filter: dict | None,
    deck_slug: str | None = None,
) -> List:
    """
    Apply post-query filtering to chunks based on RetrievalPlan.post_filter.
    
    Args:
        chunks: List of RetrievedChunk objects
        post_filter: Post-filter specification from RetrievalPlan
        deck_slug: Optional deck slug for deck_slugs filtering
        
    Returns:
        Filtered list of chunks
    """
    if not post_filter:
        return chunks
    
    filtered = []
    
    for chunk in chunks:
        # Filter by entity_type if specified
        if "entity_type" in post_filter:
            entity_type = chunk.metadata.get("entity_type")
            if entity_type != post_filter["entity_type"]:
                continue
        
        # Filter by deck_slugs if specified
        if "deck_slugs" in post_filter and deck_slug:
            deck_slugs = chunk.metadata.get("deck_slugs", [])
            # deck_slugs can be a list or a string (Chroma may serialize lists as strings)
            if isinstance(deck_slugs, str):
                # Try to parse as JSON list if it's a string representation
                try:
                    deck_slugs = json.loads(deck_slugs)
                except (json.JSONDecodeError, ValueError):
                    # If parsing fails, treat as single value or empty
                    deck_slugs = [deck_slugs] if deck_slugs else []
            
            if not (isinstance(deck_slugs, list) and deck_slug in deck_slugs):
                continue
        
        filtered.append(chunk)
    
    return filtered

