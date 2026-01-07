"""Minimal smoke test for Postgres upsert functionality."""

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

from ingestion.models import DocumentChunk
from ingestion.vectorstore import _upsert_chunks_postgres


@pytest.fixture
def unique_test_source_name():
    """Fixture to generate unique test source name that won't conflict with existing data."""
    # Use timestamp + UUID + PID for maximum uniqueness
    unique_id = f"test_smoke_{int(time.time())}_{uuid.uuid4().hex[:8]}_{os.getpid()}"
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


def test_postgres_upsert_smoke(unique_test_source_name, cleanup_test_data):
    """Test Postgres upsert with 2 small chunks."""
    # Skip if DATABASE_URL not set
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL not set, skipping Postgres test")
    # Create test chunks with unique source_name to avoid conflicts
    chunks = [
        DocumentChunk(
            id="chunk_test_001",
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
            id="chunk_test_002",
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
    
    # Truncate test data (using test source_name pattern)
    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            # Delete test documents and chunks
            cur.execute("""
                DELETE FROM chunks WHERE doc_id IN (
                    SELECT doc_id FROM documents WHERE source_name = %s
                )
            """, (unique_test_source_name,))
            cur.execute("DELETE FROM documents WHERE source_name = %s", (unique_test_source_name,))
            conn.commit()
    
    # Upsert chunks
    _upsert_chunks_postgres(chunks, embeddings)
    
    # Assert rows exist
    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            # Check document exists
            cur.execute("SELECT COUNT(*) FROM documents WHERE source_name = %s", (unique_test_source_name,))
            doc_count = cur.fetchone()[0]
            assert doc_count == 1, f"Expected 1 document, found {doc_count}"
            
            # Check chunks exist
            cur.execute("""
                SELECT COUNT(*) FROM chunks 
                WHERE doc_id IN (SELECT doc_id FROM documents WHERE source_name = %s)
            """, (unique_test_source_name,))
            chunk_count = cur.fetchone()[0]
            assert chunk_count == 2, f"Expected 2 chunks, found {chunk_count}"
            
            # Verify chunk content
            cur.execute("""
                SELECT chunk_id, content FROM chunks 
                WHERE doc_id IN (SELECT doc_id FROM documents WHERE source_name = %s)
                ORDER BY chunk_index
            """, (unique_test_source_name,))
            rows = cur.fetchall()
            assert len(rows) == 2
            assert rows[0][1] == chunks[0].text
            assert rows[1][1] == chunks[1].text
    # Cleanup is handled by cleanup_test_data fixture

