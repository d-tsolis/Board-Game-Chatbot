"""Abstract interface for vector store operations."""

from abc import ABC, abstractmethod
from typing import List, Dict, Any


class RetrievedChunk:
    """Represents a retrieved chunk with metadata."""
    
    def __init__(
        self,
        text: str,
        chunk_id: str,
        metadata: Dict[str, Any],
        distance: float | None = None
    ):
        self.text = text
        self.chunk_id = chunk_id
        self.metadata = metadata
        self.distance = distance


class VectorStore(ABC):
    """Abstract interface for vector store query operations."""
    
    @abstractmethod
    def query(
        self,
        query_embedding: List[float],
        n_results: int,
        game: str | None = None
    ) -> List[RetrievedChunk]:
        """
        Query the vector store for similar chunks.
        
        Args:
            query_embedding: The query embedding vector
            n_results: Number of results to return
            game: Optional game filter
            
        Returns:
            List of RetrievedChunk objects ordered by relevance
        """
        pass
    
    @abstractmethod
    def get_by_metadata(
        self,
        *,
        game: str,
        where: Dict[str, Any],
        limit: int
    ) -> List[RetrievedChunk]:
        """
        Query the vector store by metadata filters (no embedding similarity).
        
        Args:
            game: Game identifier to filter by
            where: Dictionary of metadata filters (e.g., {"source_type": "umdb", "entity_type": "card"})
            limit: Maximum number of results to return
            
        Returns:
            List of RetrievedChunk objects matching the metadata filters
        """
        pass

