"""Unmatched-specific retrieval plan building."""

import json
import logging
from typing import List, Tuple

from backend.app.games.base.types import QuerySpec, RetrievalPlan, RoutingDecision
from backend.app.games.unmatched.types import UnmatchedOrderingPreference
from backend.app.storage.vector_store import RetrievedChunk
from backend.app.games.unmatched.guardrails import chunk_belongs_to_deck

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


def apply_ordering_unmatched(
    chunks: List[RetrievedChunk],
    ordering_preference: UnmatchedOrderingPreference,
    deck_slug: str | None = None,
) -> List[RetrievedChunk]:
    """
    Apply Unmatched-specific ordering preference to chunks.
    
    Handles:
    - prefer_umdb: Prefer UMDB chunks first, then PDFs (up to 10)
    - prefer_pdf: Prefer PDF chunks first, then UMDB
    - deck_match_first: Prioritize UMDB chunks that match deck_slug, then others
    
    Args:
        chunks: List of RetrievedChunk objects
        ordering_preference: Ordering preference ("prefer_umdb", "prefer_pdf", "deck_match_first")
        deck_slug: Optional deck slug for deck_match_first ordering
        
    Returns:
        Ordered list of chunks
    """
    if ordering_preference == "prefer_umdb":
        # Prefer UMDB chunks first, then PDFs (up to 10)
        umdb_chunks = []
        pdf_chunks = []
        
        for chunk in chunks:
            source_type = chunk.metadata.get("source_type", "")
            source_name = chunk.metadata.get("source_name") or chunk.metadata.get("source") or ""
            
            # Check if this is a UMDB chunk
            is_umdb = (source_type == "umdb") or (str(source_name).startswith("UMDB "))
            
            if is_umdb:
                umdb_chunks.append(chunk)
            else:
                # Assume non-UMDB are PDFs/rules
                pdf_chunks.append(chunk)
        
        # Build final ordered list: UMDB chunks first, then up to 10 PDFs
        return umdb_chunks + pdf_chunks[:10]
    
    elif ordering_preference == "prefer_pdf":
        # Prefer PDF chunks first, then UMDB
        umdb_chunks = []
        pdf_chunks = []
        
        for chunk in chunks:
            source_type = chunk.metadata.get("source_type", "")
            source_name = chunk.metadata.get("source_name") or chunk.metadata.get("source") or ""
            
            is_umdb = (source_type == "umdb") or (str(source_name).startswith("UMDB "))
            
            if is_umdb:
                umdb_chunks.append(chunk)
            else:
                pdf_chunks.append(chunk)
        
        return pdf_chunks + umdb_chunks
    
    elif ordering_preference == "deck_match_first" and deck_slug:
        # Deck-scoped: prioritize UMDB chunks that match deck_slug, then others
        deck_matching_chunks = []
        non_matching_chunks = []
        
        for chunk in chunks:
            # Check deck_slugs metadata field for deck_slug match
            deck_slugs = chunk.metadata.get("deck_slugs", [])
            matches_deck = False
            
            # Handle both list and string formats
            if isinstance(deck_slugs, list):
                matches_deck = deck_slug in deck_slugs
            elif isinstance(deck_slugs, str):
                # Simple string matching (for cases where it's a single value)
                matches_deck = deck_slug == deck_slugs or deck_slug in deck_slugs.split(",")
            
            source_type = chunk.metadata.get("source_type", "")
            source_name = chunk.metadata.get("source_name") or chunk.metadata.get("source") or ""
            is_umdb = (source_type == "umdb") or (str(source_name).startswith("UMDB "))
            
            if is_umdb and matches_deck:
                deck_matching_chunks.append(chunk)
            else:
                non_matching_chunks.append(chunk)
        
        # Deck-scoped ordering: prefer deck-matching chunks, but fallback to others if no matches
        if deck_matching_chunks:
            return deck_matching_chunks + non_matching_chunks[:10]
        else:
            # Fallback to non-matching chunks if present
            return non_matching_chunks if non_matching_chunks else chunks
    
    # Default: return chunks as-is
    return chunks


def execute_metadata_enumeration(
    vector_store,
    game: str,
    requested_deck_slug: str,
    is_enumeration: bool,
) -> Tuple[List[RetrievedChunk], bool]:
    """
    Execute metadata-based enumeration retrieval for Unmatched deck-scoped queries.
    
    This is Unmatched-specific logic that queries UMDB chunks by metadata,
    filters to cards, then filters to the specific deck.
    
    Args:
        vector_store: VectorStore instance to query
        game: Game identifier
        requested_deck_slug: The deck slug to filter by
        is_enumeration: Whether this is an enumeration query
        
    Returns:
        Tuple of (chunks, is_fallback_case) where:
        - chunks: List of RetrievedChunk objects (empty if fallback needed)
        - is_fallback_case: True if metadata enumeration found zero chunks (should fallback to vector search)
    """
    # Log detected routing
    logger.info(f"[RETRIEVAL_ENUM] routing: game={game!r}, requested_deck_slug={requested_deck_slug!r}, is_enumeration={is_enumeration}")
    
    # Query by metadata: use ONLY source_type (Chroma supports single condition only)
    where_clause = {"source_type": "umdb"}  # Single condition only (Chroma limitation)
    chunks = vector_store.get_by_metadata(
        game=game,
        where=where_clause,
        limit=1000  # Large enough to get all cards
    )
    
    # Log after metadata fetch
    meta_total = len(chunks)
    logger.info(f"[RETRIEVAL_ENUM] after_metadata_fetch: meta_total={meta_total}, where={where_clause}")
    
    # Filter by entity_type="card" in Python (additional filtering not done in Chroma)
    card_chunks = []
    for chunk in chunks:
        entity_type = chunk.metadata.get("entity_type")
        if entity_type == "card":
            card_chunks.append(chunk)
    
    # Log after filtering to cards
    cards_only = len(card_chunks)
    logger.info(f"[RETRIEVAL_ENUM] after_card_filter: cards_only={cards_only}")
    
    # Log first 3 card chunks (if any)
    for i, chunk in enumerate(card_chunks[:3]):
        chunk_id = chunk.chunk_id
        metadata_keys = list(chunk.metadata.keys())
        has_entity_type = "entity_type" in chunk.metadata
        has_deck_slugs = "deck_slugs" in chunk.metadata
        deck_slugs = chunk.metadata.get("deck_slugs", None)
        deck_slugs_type = type(deck_slugs).__name__
        deck_slugs_preview = str(deck_slugs)[:100] if deck_slugs is not None else "None"
        logger.info(f"[RETRIEVAL_ENUM] card_chunk_{i+1}: chunk_id={chunk_id}, has_entity_type={has_entity_type}, has_deck_slugs={has_deck_slugs}, deck_slugs_type={deck_slugs_type}, deck_slugs_preview={deck_slugs_preview}")
    
    # Filter to ONLY chunks where requested_deck_slug is in deck_slugs metadata
    deck_chunks = []
    for chunk in card_chunks:
        deck_slugs = chunk.metadata.get("deck_slugs", [])
        # deck_slugs can be a list or a string (Chroma may serialize lists as strings)
        if isinstance(deck_slugs, str):
            # Try to parse as JSON list if it's a string representation
            try:
                deck_slugs = json.loads(deck_slugs)
            except (json.JSONDecodeError, ValueError):
                # If parsing fails, treat as single value or empty
                deck_slugs = [deck_slugs] if deck_slugs else []
        
        if isinstance(deck_slugs, list) and requested_deck_slug in deck_slugs:
            deck_chunks.append(chunk)
    
    # Log after filtering to deck
    deck_only = len(deck_chunks)
    logger.info(f"[RETRIEVAL_ENUM] after_deck_filter: deck_only={deck_only}")
    
    # Safety fallback: if metadata-based enumeration finds zero chunks, fall back to vector search
    if deck_chunks:
        return deck_chunks, False
    else:
        logger.info(f"[RETRIEVAL_ENUM] fallback_to_vector=True")
        return [], True


def postprocess_chunks_unmatched(
    chunks: List[RetrievedChunk],
    requested_deck_slug: str | None,
    deck_intent: bool,
    is_enumeration: bool,
    top_k: int,
) -> List[RetrievedChunk]:
    """
    Apply Unmatched-specific post-processing and ordering to chunks.
    
    This handles:
    - Deck-scoped ordering: prioritize deck-matching UMDB chunks, then non-UMDB chunks
    - Enumeration ordering: prefer UMDB chunks first, then PDFs (up to 10)
    
    Args:
        chunks: List of RetrievedChunk objects to order
        requested_deck_slug: Optional deck slug for deck-scoped queries
        deck_intent: Whether deck intent was detected
        is_enumeration: Whether this is an enumeration query
        
    Returns:
        Ordered list of chunks
    """
    ordered_chunks = []
    
    requested_deck_slug_for_routing = requested_deck_slug if (requested_deck_slug and deck_intent) else None
    
    if requested_deck_slug_for_routing:
        # Deck-scoped: prioritize deck-matching UMDB chunks, then up to 10 non-UMDB chunks
        deck_matching_chunks = []
        non_umdb_chunks = []
        
        for chunk in chunks:
            source_type = chunk.metadata.get("source_type", "")
            source_name = chunk.metadata.get("source_name") or chunk.metadata.get("source") or ""
            
            # Check if this is a UMDB chunk
            is_umdb = (source_type == "umdb") or (str(source_name).startswith("UMDB "))
            
            if is_umdb:
                # Check if chunk matches requested deck slug using robust helper
                if chunk_belongs_to_deck(chunk.text, requested_deck_slug_for_routing):
                    deck_matching_chunks.append(chunk)
            else:
                # Collect non-UMDB chunks (PDFs, etc.)
                non_umdb_chunks.append(chunk)
        
        # Deck-scoped ordering: prefer deck-matching chunks, but fallback to PDFs if no deck matches
        if deck_matching_chunks:
            ordered_chunks = deck_matching_chunks + non_umdb_chunks[:10]
        else:
            # Fallback to PDFs/non-UMDB chunks (rules) if present, otherwise fallback to original chunks
            if non_umdb_chunks:
                ordered_chunks = non_umdb_chunks[:top_k]
            else:
                ordered_chunks = chunks
    
    elif is_enumeration:
        # Enumeration: prefer UMDB chunks first, then PDFs (up to 10)
        umdb_chunks = []
        pdf_chunks = []
        
        for chunk in chunks:
            source_type = chunk.metadata.get("source_type", "")
            source_name = chunk.metadata.get("source_name") or chunk.metadata.get("source") or ""
            
            # Check if this is a UMDB chunk
            is_umdb = (source_type == "umdb") or (str(source_name).startswith("UMDB "))
            
            if is_umdb:
                umdb_chunks.append(chunk)
            else:
                # Assume non-UMDB are PDFs/rules
                pdf_chunks.append(chunk)
        
        # Build final ordered list: UMDB chunks first, then up to 10 PDFs
        ordered_chunks = umdb_chunks + pdf_chunks[:10]
    else:
        # Default: use original order
        ordered_chunks = chunks
    
    return ordered_chunks

