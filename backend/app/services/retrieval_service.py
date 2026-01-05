"""Retrieval service for RAG queries with deck slug detection and priority ordering."""

import re
import logging
import json
from typing import List

from backend.app.providers.embedding_provider import EmbeddingProvider
from backend.app.storage.vector_store import VectorStore, RetrievedChunk
from backend.app.schemas import Citation
from backend.app.settings import DEFAULT_GAME, DEFAULT_TOP_K
from backend.app.utils import normalize_game_id
from backend.app.games.base.types import RoutingDecision
from backend.app.games.unmatched.guardrails import chunk_belongs_to_deck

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
        is_unmatched = game == "unmatched"
        
        # Special handling for Unmatched deck-scoped enumeration queries
        # Use metadata-based retrieval instead of similarity search
        use_metadata_enumeration = is_unmatched and requested_deck_slug and is_enumeration
        
        # If deck slug is detected but no deck intent, treat as normal retrieval
        requested_deck_slug_for_routing = requested_deck_slug if (requested_deck_slug and deck_intent) else None
        
        ordered_chunks = None
        is_fallback_case = False
        
        if use_metadata_enumeration:
            # Log detected routing
            logger.info(f"[RETRIEVAL_ENUM] routing: game={game!r}, is_unmatched={is_unmatched}, requested_deck_slug={requested_deck_slug!r}, is_enumeration={is_enumeration}")
            
            # Query by metadata: use ONLY source_type (Chroma supports single condition only)
            where_clause = {"source_type": "umdb"}  # Single condition only (Chroma limitation)
            chunks = self.vector_store.get_by_metadata(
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
                ordered_chunks = deck_chunks
            else:
                logger.info(f"[RETRIEVAL_ENUM] fallback_to_vector=True")
                is_fallback_case = True
                # ordered_chunks remains None, will trigger standard retrieval below
        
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
            
            # Apply priority-based source ordering
            ordered_chunks = []
            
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

