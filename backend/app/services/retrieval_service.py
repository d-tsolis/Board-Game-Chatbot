"""Retrieval service for RAG queries with deck slug detection and priority ordering."""

import logging
from typing import List

from backend.app.providers.embedding_provider import EmbeddingProvider
from backend.app.storage.vector_store import VectorStore, RetrievedChunk
from backend.app.schemas import Citation
from backend.app.settings import DEFAULT_GAME, DEFAULT_TOP_K
from backend.app.utils import normalize_game_id
from backend.app.games.base.types import RoutingDecision

logger = logging.getLogger(__name__)




class RetrievalService:
    """Service for retrieving relevant chunks with priority-based ordering."""
    
    def __init__(
        self,
        embedding_provider: EmbeddingProvider,
        vector_store: VectorStore
    ):
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store
    
    def retrieve(
        self,
        question: str,
        game: str | None = None,
        top_k: int | None = None,
        routing: RoutingDecision | None = None
    ) -> tuple[List[RetrievedChunk], list[Citation]]:
        """
        Retrieve relevant chunks from vector store for a given question.
        
        Args:
            question: The user's question to retrieve context for
            game: Optional game identifier (defaults to DEFAULT_GAME)
            top_k: Optional number of top chunks to retrieve (defaults to DEFAULT_TOP_K)
            routing: Optional RoutingDecision from game adapter (if None, uses minimal defaults)
            
        Returns:
            Tuple of (chunks, citations) where:
            - chunks: List of RetrievedChunk objects with text and metadata
            - citations: Deduplicated list of Citation objects (unique by chunk_id)
        """
        # Normalize game identifier at entry point
        game = normalize_game_id(game)
        
        # Default parameters
        if top_k is None:
            top_k = DEFAULT_TOP_K
        
        # Use routing decision from adapter (or minimal defaults if not provided)
        if routing is None:
            routing = RoutingDecision(
                deck_slug=None,
                deck_intent=False,
                is_enumeration=False
            )
        
        requested_deck_slug = routing.deck_slug
        is_enumeration = routing.is_enumeration
        deck_intent = routing.deck_intent
        
        # If deck slug is detected but no deck intent, treat as normal retrieval
        requested_deck_slug_for_routing = requested_deck_slug if (requested_deck_slug and deck_intent) else None
        
        ordered_chunks = None
        is_fallback_case = False
        
        # Delegate to Unmatched adapter for Unmatched-specific logic
        if game == "unmatched":
            from backend.app.games.unmatched.retrieval import (
                execute_metadata_enumeration,
                postprocess_chunks_unmatched,
            )
            
            # Special handling for Unmatched deck-scoped enumeration queries
            # Use metadata-based retrieval instead of similarity search
            use_metadata_enumeration = requested_deck_slug and is_enumeration
            
            if use_metadata_enumeration:
                deck_chunks, is_fallback_case = execute_metadata_enumeration(
                    self.vector_store,
                    game,
                    requested_deck_slug,
                    is_enumeration,
                )
                if deck_chunks:
                    ordered_chunks = deck_chunks
        
        if ordered_chunks is None:
            # Standard retrieval logic for non-enumeration or non-Unmatched queries
            # Determine query size and routing strategy
            if requested_deck_slug_for_routing:
                # Deck-scoped: query with max(top_k, 250)
                query_n_results = max(top_k, 250)
            elif is_enumeration:
                # Enumeration: query with max(top_k, 120)
                query_n_results = max(top_k, 120)
            else:
                # Default behavior
                query_n_results = top_k
            
            # Embed the question
            query_embedding = self.embedding_provider.embed_query(question)
            
            # Query vector store
            chunks = self.vector_store.query(
                query_embedding=query_embedding,
                n_results=query_n_results,
                game=game
            )
            
            # Log fallback query results if this was a fallback case
            if is_fallback_case:
                fallback_chunks = len(chunks)
                logger.info(f"[RETRIEVAL_ENUM] fallback_query: n_results={query_n_results}, fallback_chunks={fallback_chunks}")
            
            # Debug logging (INFO level) for deck-scoped queries
            if requested_deck_slug:
                logger.info(f"[RETRIEVAL] Deck-scoped query: requested_deck_slug={requested_deck_slug!r}, deck_intent={deck_intent}, query_n_results={query_n_results}, total_chunks={len(chunks)}")
                # Log first 3 chunks
                for i, chunk in enumerate(chunks[:3]):
                    source_type = chunk.metadata.get("source_type", "")
                    source_name = chunk.metadata.get("source_name") or chunk.metadata.get("source") or ""
                    chunk_preview = chunk.text[:200] if chunk.text else ""
                    logger.info(f"[RETRIEVAL] Chunk {i+1}: chunk_id={chunk.chunk_id}, source_type={source_type}, source_name={source_name}, preview={chunk_preview!r}")
            
            # Handle empty results
            if not chunks:
                return [], []
            
            # Apply game-specific post-processing if needed
            if game == "unmatched":
                from backend.app.games.unmatched.retrieval import postprocess_chunks_unmatched
                ordered_chunks = postprocess_chunks_unmatched(
                    chunks,
                    requested_deck_slug,
                    deck_intent,
                    is_enumeration,
                    top_k,
                )
            else:
                # Default: use original order for non-Unmatched games
                ordered_chunks = chunks
        
        # Filter by game and build citations
        filtered_chunks = []
        citations_dict = {}  # Key: chunk_id -> Citation
        
        for chunk in ordered_chunks:
            # Extract metadata defensively (handle both 'page' and 'page_number')
            source = chunk.metadata.get("source_name") or chunk.metadata.get("source") or "Unknown"
            page = chunk.metadata.get("page")
            if page is None:
                page = chunk.metadata.get("page_number")
            if page is None:
                page = 0  # Default if not found
            
            # Convert page to int if it's a string
            try:
                page = int(page)
            except (ValueError, TypeError):
                page = 0
            
            # Optionally filter by game if game metadata exists and matches
            metadata_game = chunk.metadata.get("game")
            if metadata_game and normalize_game_id(metadata_game) != game:
                continue
            
            # Add chunk to filtered list
            filtered_chunks.append(chunk)
            
            # Build citation key for deduplication (use chunk_id to ensure uniqueness per chunk)
            citation_key = chunk.chunk_id
            
            # Only add if not already present (deduplication)
            if citation_key not in citations_dict:
                citations_dict[citation_key] = Citation(
                    source=source,
                    page=page,
                    chunk_id=chunk.chunk_id,
                    game=game,
                )
        
        # Convert citations dict to list
        citations = list(citations_dict.values())
        
        # Sanity log after retrieval
        chunks_count = len(filtered_chunks)
        citations_count = len(citations)
        logger.info(f"[RETRIEVAL] After retrieval: chunks_count={chunks_count}, citations_count={citations_count}, requested_deck_slug={requested_deck_slug!r}, deck_intent={deck_intent}, is_enumeration={is_enumeration}")
        
        return filtered_chunks, citations

