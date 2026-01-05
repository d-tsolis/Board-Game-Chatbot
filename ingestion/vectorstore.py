"""Chroma vector store for persistent document chunk storage (MVP)."""

import logging
from typing import List, Optional

import chromadb
from chromadb import PersistentClient
from chromadb.api.models.Collection import Collection

from ingestion.embeddings import embed_texts
from ingestion.models import DocumentChunk
from ingestion.settings import CHROMA_COLLECTION_NAME, CHROMA_DIR

logger = logging.getLogger(__name__)

# Module-level cache for the Chroma client
_client_cache: Optional[PersistentClient] = None


def get_client() -> PersistentClient:
    """Get or create the Chroma persistent client (cached at module level)."""
    global _client_cache
    if _client_cache is None:
        logger.info(f"Initializing Chroma client at: {CHROMA_DIR}")
        _client_cache = chromadb.PersistentClient(path=str(CHROMA_DIR))
    return _client_cache


def get_collection() -> Collection:
    """Get or create the Chroma collection."""
    client = get_client()
    collection = client.get_or_create_collection(name=CHROMA_COLLECTION_NAME)
    return collection


def reset_collection() -> Collection:
    """Delete and recreate the Chroma collection."""
    client = get_client()
    try:
        client.delete_collection(name=CHROMA_COLLECTION_NAME)
        logger.info(f"Deleted collection: {CHROMA_COLLECTION_NAME}")
    except Exception:
        # Collection may not exist, which is fine
        pass
    
    collection = client.create_collection(name=CHROMA_COLLECTION_NAME)
    logger.info(f"Created collection: {CHROMA_COLLECTION_NAME}")
    return collection


def upsert_chunks(chunks: List[DocumentChunk], embeddings: List[List[float]]) -> None:
    """
    Upsert document chunks with their embeddings into Chroma.
    
    Args:
        chunks: List of DocumentChunk objects to store
        embeddings: List of embedding vectors (each is a list of floats)
    
    Raises:
        ValueError: If lengths of chunks and embeddings don't match
    """
    if len(chunks) != len(embeddings):
        raise ValueError(
            f"Length mismatch: {len(chunks)} chunks but {len(embeddings)} embeddings"
        )
    
    if not chunks:
        logger.info("No chunks to upsert")
        return
    
    collection = get_collection()
    
    # Extract data from chunks
    ids = [chunk.id for chunk in chunks]
    documents = [chunk.text for chunk in chunks]
    metadatas = [chunk.metadata for chunk in chunks]
    
    # Debug log: print metadata keys of first 3 UMDB chunks before insert
    umdb_chunks_found = 0
    for i, metadata in enumerate(metadatas):
        if metadata.get("source_type") == "umdb":
            umdb_chunks_found += 1
            if umdb_chunks_found <= 3:
                metadata_keys = sorted(metadata.keys())
                logger.debug(f"[UPSERT_DEBUG] UMDB chunk {umdb_chunks_found} metadata keys: {metadata_keys}")
    
    # Upsert into Chroma
    collection.upsert(
        ids=ids,
        documents=documents,
        metadatas=metadatas,
        embeddings=embeddings,
    )
    
    logger.info(f"Upserted {len(chunks)} chunk(s) into collection: {CHROMA_COLLECTION_NAME}")


def count() -> int:
    """Return the number of items in the collection."""
    collection = get_collection()
    return collection.count()


if __name__ == "__main__":
    # Smoke test
    logging.basicConfig(level=logging.INFO)
    
    # Reset collection
    reset_collection()
    
    # Create 2 fake DocumentChunks
    fake_chunks = [
        DocumentChunk(
            id="chunk_test_001",
            text="This is a test chunk about board game rules.",
            metadata={
                "source_type": "test",
                "source_name": "test_doc_1",
                "page": 1,
                "chunk_index": 0,
            },
        ),
        DocumentChunk(
            id="chunk_test_002",
            text="Another test chunk with different content about gameplay mechanics.",
            metadata={
                "source_type": "test",
                "source_name": "test_doc_1",
                "page": 1,
                "chunk_index": 1,
            },
        ),
    ]
    
    # Embed them
    texts = [chunk.text for chunk in fake_chunks]
    embeddings = embed_texts(texts)
    
    # Upsert them
    upsert_chunks(fake_chunks, embeddings)
    
    # Print final count
    final_count = count()
    print(f"\nFinal collection count: {final_count}")

