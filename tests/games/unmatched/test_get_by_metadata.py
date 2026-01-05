"""Minimal smoke test for get_by_metadata with multi-field filters."""

from backend.app.storage.chroma_vector_store import ChromaVectorStore


def test_get_by_metadata_multi_field():
    """Test get_by_metadata with multi-field where clause."""
    vector_store = ChromaVectorStore()
    
    # Test case: where clause with multiple fields (the problematic case)
    chunks = vector_store.get_by_metadata(
        game="unmatched",
        where={"source_type": "umdb", "entity_type": "card"},
        limit=10
    )
    
    # Should not raise exception and should return chunks (may be empty, but should not crash)
    assert isinstance(chunks, list), "Expected list of chunks"
    assert len(chunks) >= 0, "Should return non-negative number of chunks"

