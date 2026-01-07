"""Minimal smoke test for get_by_metadata with multi-field filters."""

import os
import pytest

from backend.app.storage.postgres_vector_store import PostgresVectorStore


def test_get_by_metadata_multi_field():
    """Test get_by_metadata with multi-field where clause."""
    # Skip if DATABASE_URL not set
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL not set, skipping Postgres test")
    
    vector_store = PostgresVectorStore(database_url=database_url)
    
    # Test case: where clause with multiple fields (the problematic case)
    chunks = vector_store.get_by_metadata(
        game="unmatched",
        where={"source_type": "umdb", "entity_type": "card"},
        limit=10
    )
    
    # Should not raise exception and should return chunks (may be empty, but should not crash)
    assert isinstance(chunks, list), "Expected list of chunks"
    assert len(chunks) >= 0, "Should return non-negative number of chunks"

