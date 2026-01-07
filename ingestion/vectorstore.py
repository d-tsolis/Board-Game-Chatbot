"""Postgres vector store for persistent document chunk storage."""

import hashlib
import json
import logging
from typing import List

import psycopg

from ingestion.embeddings import embed_texts
from ingestion.models import DocumentChunk
from ingestion.settings import DATABASE_URL

logger = logging.getLogger(__name__)


def reset_collection() -> None:
    """Truncate Postgres tables."""
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE documents, chunks CASCADE")
            conn.commit()
    logger.info("Truncated documents and chunks tables")


# Metadata field mapping constants
# Documents table: direct column mappings from chunk metadata
DOCUMENTS_DIRECT_FIELDS = {"game", "source_type", "source_name", "version", "lang"}

# Chunks table: direct column mappings from chunk metadata
CHUNKS_DIRECT_FIELDS = {"game", "entity_type", "scope_key", "page", "chunk_index"}

# Fields excluded from both documents.meta and chunks.meta (already in columns)
EXCLUDED_FROM_META = DOCUMENTS_DIRECT_FIELDS | CHUNKS_DIRECT_FIELDS


def _make_doc_id(source_type: str, source_name: str) -> str:
    """Generate a stable doc_id from source_type and source_name."""
    key = f"{source_type}|{source_name}"
    hash_obj = hashlib.sha1(key.encode("utf-8"))
    hash_hex = hash_obj.hexdigest()[:12]
    return f"doc_{hash_hex}"


def upsert_chunks(chunks: List[DocumentChunk], embeddings: List[List[float]]) -> None:
    """
    Upsert document chunks with their embeddings into Postgres.
    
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
    
    _upsert_chunks_postgres(chunks, embeddings)


def _upsert_chunks_postgres(chunks: List[DocumentChunk], embeddings: List[List[float]]) -> None:
    """
    Upsert chunks into Postgres (documents first, then chunks).
    
    Mapping from chunk.metadata to database:
    - documents: doc_id (generated), game, source_type, source_name, version, lang, meta (all other fields)
    - chunks: chunk_id (chunk.id), doc_id (generated), game, entity_type, scope_key, page, chunk_index, 
              content (chunk.text), embedding, meta (all other fields)
    """
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            # Step 1: Extract unique documents and upsert them
            documents_map = {}
            for chunk in chunks:
                metadata = chunk.metadata
                source_type = metadata["source_type"]
                source_name = metadata["source_name"]
                doc_id = _make_doc_id(source_type, source_name)
                
                if doc_id not in documents_map:
                    # Map direct fields to documents table columns
                    documents_map[doc_id] = {
                        "doc_id": doc_id,
                        "game": metadata.get("game", "unmatched"),
                        "source_type": source_type,
                        "source_name": source_name,
                        "version": metadata.get("version"),
                        "lang": metadata.get("lang"),
                        "meta": {},
                    }
                
                # Collect additional metadata for doc.meta JSONB
                # All fields except direct columns go into meta
                doc_meta = documents_map[doc_id]["meta"]
                for key, value in metadata.items():
                    if key not in EXCLUDED_FROM_META:
                        # Only add if not already present (first occurrence wins)
                        if key not in doc_meta:
                            doc_meta[key] = value
            
            # Upsert documents
            if documents_map:
                doc_values = list(documents_map.values())
                for doc in doc_values:
                    cur.execute("""
                        INSERT INTO documents (doc_id, game, source_type, source_name, version, lang, meta)
                        VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
                        ON CONFLICT (doc_id) DO UPDATE SET
                            game = EXCLUDED.game,
                            source_type = EXCLUDED.source_type,
                            source_name = EXCLUDED.source_name,
                            version = EXCLUDED.version,
                            lang = EXCLUDED.lang,
                            meta = EXCLUDED.meta
                    """, (
                        doc["doc_id"],
                        doc["game"],
                        doc["source_type"],
                        doc["source_name"],
                        doc["version"],
                        doc["lang"],
                        json.dumps(doc["meta"]),
                    ))
                logger.info(f"Upserted {len(doc_values)} document(s)")
            
            # Step 2: Upsert chunks
            for chunk, embedding in zip(chunks, embeddings):
                metadata = chunk.metadata
                doc_id = _make_doc_id(metadata["source_type"], metadata["source_name"])
                
                # Map direct fields to chunks table columns
                game = metadata.get("game", "unmatched")
                entity_type = metadata.get("entity_type", "unknown")
                scope_key = metadata.get("scope_key")
                page = metadata.get("page")
                chunk_index = metadata.get("chunk_index")
                
                # Build chunk.meta JSONB (all fields except direct columns)
                chunk_meta = {}
                for key, value in metadata.items():
                    if key not in EXCLUDED_FROM_META:
                        chunk_meta[key] = value
                
                # Format embedding as PostgreSQL array string for vector type
                embedding_array_str = "[" + ",".join(map(str, embedding)) + "]"
                
                cur.execute("""
                    INSERT INTO chunks (
                        chunk_id, doc_id, game, entity_type, scope_key, page, chunk_index,
                        content, embedding, meta
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::vector, %s::jsonb)
                    ON CONFLICT (chunk_id) DO UPDATE SET
                        doc_id = EXCLUDED.doc_id,
                        game = EXCLUDED.game,
                        entity_type = EXCLUDED.entity_type,
                        scope_key = EXCLUDED.scope_key,
                        page = EXCLUDED.page,
                        chunk_index = EXCLUDED.chunk_index,
                        content = EXCLUDED.content,
                        embedding = EXCLUDED.embedding,
                        meta = EXCLUDED.meta
                """, (
                    chunk.id,
                    doc_id,
                    game,
                    entity_type,
                    scope_key,
                    page,
                    chunk_index,
                    chunk.text,
                    embedding_array_str,
                    json.dumps(chunk_meta),
                ))
            
            conn.commit()
            logger.info(f"Upserted {len(chunks)} chunk(s) into Postgres")


def count() -> int:
    """Return the number of chunks in Postgres."""
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM chunks")
            return cur.fetchone()[0]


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

