"""Generic retrieval engine for executing retrieval plans."""

import logging
from typing import List, cast, Optional, Any

from backend.app.providers.embedding_provider import EmbeddingProvider
from backend.app.storage.vector_store import VectorStore, RetrievedChunk
from backend.app.schemas import Citation
from backend.app.games.base.types import QuerySpec, RetrievalPlan
from backend.app.utils import normalize_game_id
from backend.app.observability.langfuse_client import truncate_ids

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
        trace_ctx: Optional[Any] = None,
    ) -> tuple[List[RetrievedChunk], list[Citation]]:
        """
        Execute a retrieval plan and return chunks with citations.
        
        Runs one or more queries, merges/dedupes results, applies ordering,
        and builds citations. Does not contain game-specific logic.
        
        Args:
            plan: RetrievalPlan specifying queries and ordering preferences
            question: The user's question (for embedding generation)
            trace_ctx: Optional trace context for observability (should be passed when called inside a span)
            
        Returns:
            Tuple of (chunks, citations) where:
            - chunks: List of RetrievedChunk objects with text and metadata
            - citations: Deduplicated list of Citation objects (unique by chunk_id)
        """
        all_chunks = []
        query_metadata_list = []
        
        # Execute all queries in the plan
        for query_spec in plan.queries:
            query_chunk_ids = []
            
            if query_spec.use_embedding:
                # Embedding-based query
                query_embedding = self.embedding_provider.embed_query(question)
                chunks = self.vector_store.query(
                    query_embedding=query_embedding,
                    n_results=query_spec.n_results,
                    game=query_spec.game
                )
                query_type = "embedding"
            else:
                # Metadata-only query
                chunks = self.vector_store.get_by_metadata(
                    game=query_spec.game,
                    where=query_spec.where or {},
                    limit=query_spec.n_results
                )
                query_type = "metadata"
            
            # Collect chunk IDs for this query
            for chunk in chunks:
                if chunk.chunk_id:
                    query_chunk_ids.append(chunk.chunk_id)
            
            # Truncate chunk IDs for metadata
            truncated_chunk_ids = truncate_ids(query_chunk_ids, max_length=50)
            
            # Build filters summary (strings/ints/bools only, no complex objects)
            filters_summary = {}
            if query_spec.where:
                # Summarize filter keys and values as simple types only
                for k, v in query_spec.where.items():
                    if isinstance(v, (str, int, float, bool)):
                        filters_summary[str(k)] = v
                    elif isinstance(v, list):
                        # Convert list items to simple types
                        filters_summary[str(k)] = [str(item) if not isinstance(item, (str, int, float, bool)) else item for item in v]
                    else:
                        # For complex types, just store the type name
                        filters_summary[str(k)] = type(v).__name__
            
            # Store query metadata (already JSON-serializable)
            query_metadata = {
                "query_type": query_type,
                "filters_summary": filters_summary,
                "top_k": query_spec.n_results,
                "chunk_ids": truncated_chunk_ids,  # Already a list, truncated
                "chunks_returned": len(chunks),
            }
            query_metadata_list.append(query_metadata)
            
            all_chunks.extend(chunks)
        
        # Get game from first query (all queries should have same game)
        game = plan.queries[0].game if plan.queries else None
        
        # Apply post-filter if specified
        if plan.post_filter:
            # Delegate to Unmatched adapter for Unmatched-specific post-filtering
            if game == "unmatched":
                from backend.app.games.unmatched.retrieval import apply_post_filter
                all_chunks = apply_post_filter(
                    all_chunks,
                    plan.post_filter,
                    deck_slug=plan.deck_slug
                )
            else:
                # Generic post-filtering (if needed for other games in future)
                all_chunks = self._apply_post_filter(
                    all_chunks,
                    plan.post_filter,
                    deck_slug=plan.deck_slug
                )
        
        # Handle empty results
        if not all_chunks:
            return [], []
        
        # Apply ordering preferences
        # Delegate to Unmatched adapter for Unmatched-specific ordering
        if game == "unmatched" and plan.ordering_preference in ("prefer_umdb", "prefer_pdf", "deck_match_first"):
            from backend.app.games.unmatched.retrieval import apply_ordering_unmatched
            from backend.app.games.unmatched.types import UnmatchedOrderingPreference
            # Type cast is safe here because we've checked the value is one of the Unmatched ordering preferences
            ordered_chunks = apply_ordering_unmatched(
                all_chunks,
                cast(UnmatchedOrderingPreference, plan.ordering_preference),
                plan.deck_slug
            )
        else:
            # Generic ordering (or "none")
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
        
        # Note: Span metadata updates should be done by the caller inside the span block
        # This method does not set span metadata to ensure updates happen only inside span contexts
        
        return filtered_chunks, citations
    
    def _apply_post_filter(
        self,
        chunks: List[RetrievedChunk],
        post_filter: dict,
        deck_slug: str | None = None,
    ) -> List[RetrievedChunk]:
        """
        Apply generic post-query filtering to chunks based on RetrievalPlan.post_filter.
        
        This is a generic implementation for non-Unmatched games.
        Unmatched-specific filtering (entity_type, deck_slugs) is handled by the adapter.
        
        Args:
            chunks: List of RetrievedChunk objects
            post_filter: Post-filter specification from RetrievalPlan
            deck_slug: Optional deck slug (not used in generic implementation)
            
        Returns:
            Filtered list of chunks
        """
        # Generic implementation: no filtering for non-Unmatched games
        # (Can be extended for other games in the future)
        return chunks
    
    def _apply_ordering(
        self,
        chunks: List[RetrievedChunk],
        ordering_preference: str,
        deck_slug: str | None = None,
    ) -> List[RetrievedChunk]:
        """
        Apply generic ordering preference to chunks.
        
        This handles only "none" ordering for generic games.
        Unmatched-specific ordering (prefer_umdb, prefer_pdf, deck_match_first) is handled by the adapter.
        
        Args:
            chunks: List of RetrievedChunk objects
            ordering_preference: Ordering preference from RetrievalPlan
            deck_slug: Optional deck slug (not used in generic implementation)
            
        Returns:
            Ordered list of chunks
        """
        if ordering_preference == "none":
            return chunks
        
        # Default: return chunks as-is for generic games
        # (Unmatched-specific ordering is handled by adapter)
        return chunks

