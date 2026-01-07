"""Minimal smoke test for PostgresVectorStore.query() functionality."""

import os
import sys
import time
import uuid
from pathlib import Path

import pytest
import psycopg

# Add project root to path when running as script
project_root = Path(__file__).parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from backend.app.storage.postgres_vector_store import PostgresVectorStore
from ingestion.models import DocumentChunk
from ingestion.vectorstore import _upsert_chunks_postgres


@pytest.fixture
def unique_test_source_name():
    """Fixture to generate unique test source name that won't conflict with existing data."""
    # Use timestamp + UUID + PID for maximum uniqueness
    unique_id = f"test_query_{int(time.time())}_{uuid.uuid4().hex[:8]}_{os.getpid()}"
    return unique_id


@pytest.fixture
def cleanup_test_data(unique_test_source_name):
    """Fixture to ensure test data is cleaned up even if test fails."""
    yield unique_test_source_name
    
    # Cleanup after test (only if DATABASE_URL is set)
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        try:
            with psycopg.connect(database_url) as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        DELETE FROM chunks WHERE doc_id IN (
                            SELECT doc_id FROM documents WHERE source_name = %s
                        )
                    """, (unique_test_source_name,))
                    cur.execute("DELETE FROM documents WHERE source_name = %s", (unique_test_source_name,))
                    conn.commit()
        except Exception:
            # Ignore cleanup errors
            pass


def test_postgres_query_smoke(unique_test_source_name, cleanup_test_data):
    """Test PostgresVectorStore.query() with 2 chunks."""
    # Skip if DATABASE_URL not set
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL not set, skipping Postgres test")
    # Create test chunks with unique source_name to avoid conflicts
    chunks = [
        DocumentChunk(
            id="chunk_query_001",
            text="This is a test chunk about board game rules.",
            metadata={
                "source_type": "test",
                "source_name": unique_test_source_name,
                "game": "unmatched",
                "page": 1,
                "chunk_index": 0,
                "entity_type": "test",
            },
        ),
        DocumentChunk(
            id="chunk_query_002",
            text="Another test chunk with different content.",
            metadata={
                "source_type": "test",
                "source_name": unique_test_source_name,
                "game": "unmatched",
                "page": 1,
                "chunk_index": 1,
                "entity_type": "test",
            },
        ),
    ]
    
    # Create fake embeddings (384 dimensions)
    embeddings = [
        [0.1] * 384,
        [0.2] * 384,
    ]
    
    # Cleanup any existing test data (in case of previous failed test)
    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                DELETE FROM chunks WHERE doc_id IN (
                    SELECT doc_id FROM documents WHERE source_name = %s
                )
            """, (unique_test_source_name,))
            cur.execute("DELETE FROM documents WHERE source_name = %s", (unique_test_source_name,))
            conn.commit()
    
    # Upsert chunks
    _upsert_chunks_postgres(chunks, embeddings)
    
    # Test query - use embedding similar to first chunk
    query_embedding = [0.11] * 384  # Close to first chunk's embedding [0.1] * 384
    vector_store = PostgresVectorStore(database_url=database_url)
    results = vector_store.query(
        query_embedding=query_embedding,
        n_results=1,
        game="unmatched"
    )
    
    # Assert results
    assert len(results) == 1, f"Expected 1 result, got {len(results)}"
    assert results[0].chunk_id is not None, "Result should have chunk_id"
    assert results[0].text is not None and len(results[0].text) > 0, "Result should have content"
    # Cleanup is handled by cleanup_test_data fixture

