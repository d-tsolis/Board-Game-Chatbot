"""Generic retrieval engine for executing retrieval plans."""

import logging
from typing import List

from backend.app.providers.embedding_provider import EmbeddingProvider
from backend.app.storage.vector_store import VectorStore, RetrievedChunk
from backend.app.schemas import Citation
from backend.app.games.base.types import QuerySpec, RetrievalPlan
from backend.app.utils import normalize_game_id

logger = logging.getLogger(__name__)


class RetrievalEngine:
    """Generic engine for executing retrieval plans."""
    
    def __init__(
        self,
        embedding_provider: EmbeddingProvider,
        vector_store: VectorStore
    ):
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store
    
    def execute(
        self,
        plan: RetrievalPlan,
        question: str,
    ) -> tuple[List[RetrievedChunk], list[Citation]]:
        """
        Execute a retrieval plan and return chunks with citations.
        
        Runs one or more queries, merges/dedupes results, applies ordering,
        and builds citations. Does not contain game-specific logic.
        
        Args:
            plan: RetrievalPlan specifying queries and ordering preferences
            question: The user's question (for embedding generation)
            
        Returns:
            Tuple of (chunks, citations) where:
            - chunks: List of RetrievedChunk objects with text and metadata
            - citations: Deduplicated list of Citation objects (unique by chunk_id)
        """
        all_chunks = []
        
        # Execute all queries in the plan
        for query_spec in plan.queries:
            if query_spec.use_embedding:
                # Embedding-based query
                query_embedding = self.embedding_provider.embed_query(question)
                chunks = self.vector_store.query(
                    query_embedding=query_embedding,
                    n_results=query_spec.n_results,
                    game=query_spec.game
                )
            else:
                # Metadata-only query
                chunks = self.vector_store.get_by_metadata(
                    game=query_spec.game,
                    where=query_spec.where or {},
                    limit=query_spec.n_results
                )
            
            all_chunks.extend(chunks)
        
        # Apply post-filter if specified
        if plan.post_filter:
            all_chunks = self._apply_post_filter(
                all_chunks,
                plan.post_filter,
                deck_slug=plan.deck_slug
            )
        
        # Handle empty results
        if not all_chunks:
            return [], []
        
        # Apply ordering preferences
        ordered_chunks = self._apply_ordering(
            all_chunks,
            plan.ordering_preference,
            plan.deck_slug
        )
        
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
            if metadata_game and normalize_game_id(metadata_game) != plan.queries[0].game:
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
                    game=plan.queries[0].game,
                )
        
        # Convert citations dict to list
        citations = list(citations_dict.values())
        
        # Log after retrieval
        chunks_count = len(filtered_chunks)
        citations_count = len(citations)
        logger.info(
            f"[RETRIEVAL_ENGINE] After execution: chunks_count={chunks_count}, "
            f"citations_count={citations_count}, ordering={plan.ordering_preference}"
        )
        
        return filtered_chunks, citations
    
    def _apply_post_filter(
        self,
        chunks: List[RetrievedChunk],
        post_filter: dict,
        deck_slug: str | None = None,
    ) -> List[RetrievedChunk]:
        """
        Apply post-query filtering to chunks based on RetrievalPlan.post_filter.
        
        Generic implementation that filters by metadata fields only.
        
        Args:
            chunks: List of RetrievedChunk objects
            post_filter: Post-filter specification from RetrievalPlan
            deck_slug: Optional deck slug for deck_slugs filtering
            
        Returns:
            Filtered list of chunks
        """
        import json
        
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
    
    def _apply_ordering(
        self,
        chunks: List[RetrievedChunk],
        ordering_preference: str,
        deck_slug: str | None = None,
    ) -> List[RetrievedChunk]:
        """
        Apply ordering preference to chunks.
        
        Args:
            chunks: List of RetrievedChunk objects
            ordering_preference: Ordering preference from RetrievalPlan
            deck_slug: Optional deck slug for deck-matching ordering
            
        Returns:
            Ordered list of chunks
        """
        if ordering_preference == "none":
            return chunks
        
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
            # Deck-scoped: prioritize chunks that match deck_slug in metadata, then others
            # This uses only metadata fields, no game-specific logic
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

