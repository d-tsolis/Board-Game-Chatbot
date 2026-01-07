"""Minimal core smoke tests for base adapter and registry."""

import os
import sys
from pathlib import Path

import pytest

# Add project root to path when running as script
project_root = Path(__file__).parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from backend.app.games.registry import get_adapter
from backend.app.games.base.adapter import BaseGameAdapter
from backend.app.services.ask_service import AskService
from backend.app.services.retrieval_engine import RetrievalEngine
from backend.app.providers.embedding_provider import EmbeddingProvider
from backend.app.storage.postgres_vector_store import PostgresVectorStore
from backend.app.schemas import AskRequest


def test_unknown_game_id_falls_back_to_base_adapter():
    """Test that unknown game_id falls back to BaseGameAdapter without crashing."""
    # Test with an unknown game_id
    adapter = get_adapter("unknown-game-xyz")
    
    # Should return BaseGameAdapter instance
    assert isinstance(adapter, BaseGameAdapter)
    
    # Should be able to route without crashing
    routing = adapter.route("What is this game about?")
    assert routing is not None
    assert routing.deck_slug is None
    assert routing.deck_intent is False
    
    # Should be able to build retrieval plan without crashing
    plan = adapter.build_retrieval_plan(
        question="What is this game about?",
        top_k=5,
        routing=routing,
        game="unknown-game-xyz",
    )
    assert plan is not None
    assert len(plan.queries) > 0


def test_empty_retrieval_returns_deterministic_idk():
    """Test that empty retrieval returns deterministic IDK response."""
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
    ask_service = AskService(retrieval_engine=retrieval_engine)
    
    # Use a question that will return empty results (non-existent game with impossible query)
    request = AskRequest(
        question="What is the answer to this impossible question about nonexistent game?",
        game="unknown-game-xyz",
        top_k=5
    )
    
    response = ask_service.handle_ask(request)
    
    # Should return deterministic IDK response
    assert response.answer == "I don't know from the provided sources."
    assert response.needs_clarification is True
    assert len(response.citations) == 0
    assert response.confidence == 0.0

