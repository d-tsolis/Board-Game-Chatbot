"""Regression test for deck intent classification fix.

Tests that general rulebook questions with possessive names (like "Shredder's foot soldiers")
are answered from PDF chunks even when a deck slug is detected, rather than hard-failing
when no deck-matching UMDB chunks are found.
"""

import os
import pytest

from backend.app.providers.embedding_provider import EmbeddingProvider
from backend.app.storage.postgres_vector_store import PostgresVectorStore
from backend.app.services.retrieval_engine import RetrievalEngine
from backend.app.games.registry import get_adapter
from backend.app.utils import normalize_game_id


def test_regression_deck_intent():
    """Test that rulebook questions are answered even when deck slug is detected."""
    # Skip if DATABASE_URL not set
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL not set, skipping Postgres test")
    
    # Initialize services
    embedding_provider = EmbeddingProvider()
    vector_store = PostgresVectorStore(database_url=database_url)
    retrieval_engine = RetrievalEngine(
        embedding_provider=embedding_provider,
        vector_store=vector_store
    )
    
    # Test case: question that detects deck slug but should be answered from PDFs
    question = "Can i pass through shredder's foot soldiers if used as a hero without boosting?"
    game = "unmatched"
    normalized_game = normalize_game_id(game)
    
    # Get adapter and build retrieval plan
    adapter = get_adapter(normalized_game)
    routing = adapter.route(question)
    plan = adapter.build_retrieval_plan(
        question=question,
        top_k=6,
        routing=routing,
        game=normalized_game,
    )
    
    # Execute retrieval plan
    chunks, citations = retrieval_engine.execute(
        plan=plan,
        question=question,
    )
    
    # Assertions
    assert len(chunks) >= 1, f"Expected at least 1 chunk, got {len(chunks)}"
    assert len(citations) >= 1, f"Expected at least 1 citation, got {len(citations)}"
    
    # Check that at least one chunk has source_type="pdf"
    pdf_chunks = [chunk for chunk in chunks if chunk.metadata.get("source_type") == "pdf"]
    assert len(pdf_chunks) >= 1, f"Expected at least 1 PDF chunk, got {len(pdf_chunks)}. Chunk source_types: {[chunk.metadata.get('source_type') for chunk in chunks]}"

