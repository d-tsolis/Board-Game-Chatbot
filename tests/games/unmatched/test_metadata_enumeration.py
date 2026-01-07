"""Tests for metadata enumeration path returning only UMDB card chunks scoped to deck_slug."""

from unittest.mock import Mock
from backend.app.games.unmatched.retrieval import execute_metadata_enumeration
from backend.app.storage.vector_store import RetrievedChunk


def test_metadata_enumeration_returns_only_umdb_card_chunks_scoped_to_deck():
    """Test that metadata enumeration path returns only UMDB card chunks scoped to deck_slug."""
    # Create mock vector store
    mock_vector_store = Mock()
    
    # Create test chunks: mix of card/non-card and medusa/other decks
    test_chunks = [
        # Medusa card (should be included)
        RetrievedChunk(
            text="Medusa card text",
            chunk_id="chunk_1",
            metadata={
                "source_type": "umdb",
                "entity_type": "card",
                "deck_slugs": '["medusa"]',  # JSON string format
                "card_slug": "medusa-card-1"
            }
        ),
        # Medusa card with list format (should be included)
        RetrievedChunk(
            text="Medusa card text 2",
            chunk_id="chunk_2",
            metadata={
                "source_type": "umdb",
                "entity_type": "card",
                "deck_slugs": ["medusa"],  # List format
                "card_slug": "medusa-card-2"
            }
        ),
        # Other deck card (should be excluded)
        RetrievedChunk(
            text="Black Widow card text",
            chunk_id="chunk_3",
            metadata={
                "source_type": "umdb",
                "entity_type": "card",
                "deck_slugs": '["black-widow"]',
                "card_slug": "black-widow-card-1"
            }
        ),
        # Non-card UMDB entity (should be excluded)
        RetrievedChunk(
            text="Set text",
            chunk_id="chunk_4",
            metadata={
                "source_type": "umdb",
                "entity_type": "set",
                "set_slug": "some-set"
            }
        ),
        # PDF chunk (should be excluded)
        RetrievedChunk(
            text="PDF text",
            chunk_id="chunk_5",
            metadata={
                "source_type": "pdf",
                "source_name": "rules.pdf",
                "page": 1
            }
        ),
    ]
    
    # Mock get_by_metadata to return only Medusa card chunks (database filters by deck_slug)
    mock_vector_store.get_by_metadata.return_value = [
        chunk for chunk in test_chunks 
        if chunk.metadata.get("source_type") == "umdb" 
        and chunk.metadata.get("entity_type") == "card"
        and chunk.metadata.get("card_slug") in ["medusa-card-1", "medusa-card-2"]
    ]
    
    # Execute metadata enumeration
    chunks, is_fallback = execute_metadata_enumeration(
        vector_store=mock_vector_store,
        game="unmatched",
        requested_deck_slug="medusa",
        is_enumeration=True,
    )
    
    # Should not be fallback case (we have matching chunks)
    assert is_fallback is False
    
    # Should return only Medusa card chunks
    assert len(chunks) == 2
    assert all(chunk.metadata.get("entity_type") == "card" for chunk in chunks)
    assert all(chunk.metadata.get("card_slug") in ["medusa-card-1", "medusa-card-2"] for chunk in chunks)
    
    # Verify get_by_metadata was called with correct parameters
    # Postgres filters by source_type, entity_type, and deck_slug in database query
    mock_vector_store.get_by_metadata.assert_called_once_with(
        game="unmatched",
        where={"source_type": "umdb", "entity_type": "card", "deck_slug": "medusa"},
        limit=1000
    )


def test_metadata_enumeration_empty_results_triggers_fallback():
    """Test that empty metadata enumeration results trigger fallback."""
    # Create mock vector store that returns empty results
    mock_vector_store = Mock()
    mock_vector_store.get_by_metadata.return_value = []
    
    # Execute metadata enumeration
    chunks, is_fallback = execute_metadata_enumeration(
        vector_store=mock_vector_store,
        game="unmatched",
        requested_deck_slug="medusa",
        is_enumeration=True,
    )
    
    # Should be fallback case
    assert is_fallback is True
    assert len(chunks) == 0

