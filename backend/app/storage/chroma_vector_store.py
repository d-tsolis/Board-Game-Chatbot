"""Chroma implementation of VectorStore interface."""

from typing import List, Dict, Any

from ingestion.vectorstore import get_collection

from backend.app.storage.vector_store import VectorStore, RetrievedChunk


class ChromaVectorStore(VectorStore):
    """Chroma-based implementation of VectorStore."""
    
    def query(
        self,
        query_embedding: List[float],
        n_results: int,
        game: str | None = None
    ) -> List[RetrievedChunk]:
        """
        Query Chroma collection for similar chunks.
        
        Args:
            query_embedding: The query embedding vector
            n_results: Number of results to return
            game: Optional game filter (applied post-query in retrieval_service)
            
        Returns:
            List of RetrievedChunk objects ordered by relevance
        """
        collection = get_collection()
        
        # Build query parameters
        query_params = {
            "query_embeddings": [query_embedding],
            "n_results": n_results,
        }
        
        # Query Chroma
        results = collection.query(**query_params)
        
        # Handle empty results
        if not results["ids"] or not results["ids"][0]:
            return []
        
        # Extract results
        ids = results["ids"][0]
        documents = results["documents"][0]
        metadatas = results["metadatas"][0]
        distances = results.get("distances", [None] * len(ids))[0] if results.get("distances") else [None] * len(ids)
        
        # Build RetrievedChunk objects
        chunks = []
        for i, (chunk_id, doc_text, metadata) in enumerate(zip(ids, documents, metadatas)):
            distance = distances[i] if i < len(distances) else None
            chunks.append(
                RetrievedChunk(
                    text=doc_text,
                    chunk_id=chunk_id,
                    metadata=metadata,
                    distance=distance
                )
            )
        
        return chunks
    
    def get_by_metadata(
        self,
        *,
        game: str,
        where: Dict[str, Any],
        limit: int
    ) -> List[RetrievedChunk]:
        """
        Query Chroma collection by metadata filters.
        
        Args:
            game: Game identifier (used for Python-side filtering, not in Chroma query)
            where: Dictionary with exactly ONE metadata filter key (Chroma limitation)
            limit: Maximum number of results to return
            
        Returns:
            List of RetrievedChunk objects matching the metadata filters and game
        """
        collection = get_collection()
        
        # Chroma where filters only support a single condition
        # Use only the first (and should be only) key from where dict
        if not where:
            where_clause = None
        else:
            # Extract single key-value pair (Chroma limitation: single condition only)
            key = next(iter(where))
            value = where[key]
            where_clause = {key: value}
        
        # Use Chroma's get() method with where filter (single condition only)
        results = collection.get(
            where=where_clause,
            limit=limit
        )
        
        # Handle empty results
        if not results["ids"]:
            return []
        
        # Extract results
        ids = results["ids"]
        documents = results["documents"]
        metadatas = results["metadatas"]
        
        # Build RetrievedChunk objects (no distance for metadata queries)
        # Filter by game in Python (since Chroma only supports single condition)
        chunks = []
        for i, (chunk_id, doc_text, metadata) in enumerate(zip(ids, documents, metadatas)):
            # Filter by game in Python (game filtering not done in Chroma query)
            metadata_game = metadata.get("game")
            if metadata_game and metadata_game != game:
                continue
            
            chunks.append(
                RetrievedChunk(
                    text=doc_text,
                    chunk_id=chunk_id,
                    metadata=metadata,
                    distance=None
                )
            )
        
        return chunks

