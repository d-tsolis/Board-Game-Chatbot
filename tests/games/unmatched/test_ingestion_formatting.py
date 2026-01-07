"""Tests for Unmatched ingestion formatting and metadata extraction."""

import json
from ingestion.games.unmatched.chunking import process_unmatched_page
from ingestion.games.unmatched.umdb_ingest import _format_card_page


def test_ingestion_formatting_and_metadata_extraction():
    """Test that Unmatched ingestion formatting + metadata extraction works on a tiny fixture card JSON."""
    # Create a minimal fixture card JSON (1 card)
    fixture_card = {
        "slug": "test-card-slug",
        "title": "Test Card Title",
        "type": "Attack",
        "value": 3,
        "boost": 1,
        "basicText": "Basic effect text",
        "immediateText": "Immediate effect text",
        "decks": [
            {
                "name": "Medusa",
                "slug": "medusa",
                "characterName": "Medusa",
                "quantity": 2
            }
        ],
        "tags": ["test", "fixture"]
    }
    
    # Format card into page dict
    page = _format_card_page(fixture_card)
    
    assert page is not None
    assert page["source_name"] == "UMDB /api/db/cards (cached)"
    assert page["page_number"] == 0
    assert "UMDB_CARD" in page["text"]
    assert "test-card-slug" in page["text"]
    assert "Test Card Title" in page["text"]
    assert "Type: Attack" in page["text"]
    assert "Value: 3" in page["text"]
    assert "Boost: 1" in page["text"]
    assert "Deck/Hero: Medusa (slug=medusa)" in page["text"]
    assert "Quantity in deck: 2" in page["text"]
    assert "Effect: Basic effect text" in page["text"]
    assert "Immediately: Immediate effect text" in page["text"]
    assert "Tags: test, fixture" in page["text"]
    
    # Process page through chunking to extract metadata
    chunks = process_unmatched_page(
        page=page,
        index_in_pages=0,
        chunk_size=1000,
        overlap=0,
        game="unmatched"
    )
    
    # Should produce exactly one chunk (UMDB pages are single-chunk)
    assert len(chunks) == 1
    
    chunk = chunks[0]
    
    # Verify metadata extraction
    assert chunk.metadata["source_type"] == "umdb"
    assert chunk.metadata["source_name"] == "UMDB /api/db/cards (cached)"
    assert chunk.metadata["page"] == 0
    assert chunk.metadata["chunk_index"] == 0
    assert chunk.metadata["game"] == "unmatched"
    assert chunk.metadata["entity_type"] == "card"
    assert chunk.metadata["card_slug"] == "test-card-slug"
    assert chunk.metadata["card_title"] == "Test Card Title"
    
    # Verify deck_slugs metadata (should be a list for Postgres)
    assert "deck_slugs" in chunk.metadata
    deck_slugs_value = chunk.metadata["deck_slugs"]
    # Handle both list and JSON string (for backward compatibility)
    if isinstance(deck_slugs_value, str):
        deck_slugs = json.loads(deck_slugs_value)
    else:
        deck_slugs = deck_slugs_value
    assert isinstance(deck_slugs, list)
    assert deck_slugs == ["medusa"]
    
    # Verify chunk text contains formatted content
    assert "UMDB_CARD" in chunk.text
    assert "Test Card Title" in chunk.text
    assert "medusa" in chunk.text.lower()
    
    # Verify chunk_id is generated
    assert chunk.id is not None
    assert chunk.id.startswith("chunk_")

