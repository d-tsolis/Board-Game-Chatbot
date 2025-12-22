"""Local embeddings using sentence-transformers for MVP."""

import logging
from typing import List

from sentence_transformers import SentenceTransformer

from ingestion.settings import EMBEDDING_MODEL_NAME

logger = logging.getLogger(__name__)

# Private module-level cache for lazy loading
_model_cache: SentenceTransformer | None = None


def get_model() -> SentenceTransformer:
    """Get or load the sentence transformer model (lazy-loaded, cached)."""
    global _model_cache
    if _model_cache is None:
        logger.info(f"Loading embedding model: {EMBEDDING_MODEL_NAME}")
        _model_cache = SentenceTransformer(EMBEDDING_MODEL_NAME)
    return _model_cache


def embed_texts(texts: List[str], batch_size: int = 32) -> List[List[float]]:
    """
    Embed a list of texts using the local sentence transformer model.
    
    Args:
        texts: List of text strings to embed
        batch_size: Batch size for encoding (default: 32)
        
    Returns:
        List of embedding vectors (each is a list of floats)
    """
    if not texts:
        return []
    
    # Defensive: strip texts and replace None with empty string
    cleaned_texts = [str(text).strip() if text is not None else "" for text in texts]
    
    model = get_model()
    
    # Encode with batching and normalization
    embeddings = model.encode(
        cleaned_texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        show_progress_bar=False
    )
    
    # Convert numpy arrays to plain Python lists
    result = [embedding.tolist() for embedding in embeddings]
    
    logger.info(f"Embedded {len(texts)} text(s) using model: {EMBEDDING_MODEL_NAME}")
    
    return result


def embed_query(text: str) -> List[float]:
    """
    Embed a single query text.
    
    Args:
        text: Single text string to embed
        
    Returns:
        Embedding vector as a list of floats
    """
    return embed_texts([text])[0]


if __name__ == "__main__":
    # Smoke test
    logging.basicConfig(level=logging.INFO)
    
    test_texts = [
        "What are the rules for movement?",
        "How do I win the game?",
        "What is King Arthur's ability?"
    ]
    
    embeddings = embed_texts(test_texts)
    
    for i, (text, emb) in enumerate(zip(test_texts, embeddings), 1):
        print(f"\nText {i}: {text}")
        print(f"Vector length: {len(emb)}")
        print(f"First 5 values: {emb[:5]}")

