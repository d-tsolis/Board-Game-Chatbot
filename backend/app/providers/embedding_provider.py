"""Embedding provider wrapping ingestion.embeddings.embed_query."""

from typing import List

from ingestion.embeddings import embed_query


class EmbeddingProvider:
    """Provider for embedding queries."""
    
    def embed_query(self, text: str) -> List[float]:
        """
        Embed a single query text.
        
        Args:
            text: The text to embed
            
        Returns:
            Embedding vector as a list of floats
        """
        return embed_query(text)

