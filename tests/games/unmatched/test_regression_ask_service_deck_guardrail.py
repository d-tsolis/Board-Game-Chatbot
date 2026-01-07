"""Regression test for AskService deck-scope guardrail fix.

Tests that PDF-based answers are not incorrectly blocked by deck-scope guardrail.
Specifically:
1. Shredder foot soldiers question should return at least 1 citation from a PDF (source_type/pdf)
2. Medusa deck discard enumeration still works (deck-scoped questions still work)
"""

import os
import pytest

from backend.app.providers.embedding_provider import EmbeddingProvider
from backend.app.storage.postgres_vector_store import PostgresVectorStore
from backend.app.services.retrieval_engine import RetrievalEngine
from backend.app.services.ask_service import AskService
from backend.app.schemas import AskRequest


def test_shredder_pdf_answer():
    """Test that Shredder question returns PDF citations (not blocked by guardrail)."""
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
    
    # Test case: question that detects deck slug but should be answered from PDFs
    question = "Can i pass through shredder's foot soldiers if used as a hero without boosting?"
    game = "unmatched"
    
    # Call handle_ask
    request = AskRequest(question=question, game=game)
    response = ask_service.handle_ask(request)
    
    # Assertions
    assert not response.needs_clarification or response.answer.strip() != "I don't know from the provided sources.", \
        f"Expected answer, got IDK. Answer: {response.answer!r}"
    assert len(response.citations) >= 1, f"Expected at least 1 citation, got {len(response.citations)}"
    
    # Check that at least one citation is from a PDF (source doesn't start with "UMDB")
    pdf_citations = [c for c in response.citations if not c.source.startswith("UMDB")]
    assert len(pdf_citations) >= 1, \
        f"Expected at least 1 PDF citation, got {len(pdf_citations)}. Sources: {[c.source for c in response.citations]}"


def test_medusa_deck_enumeration():
    """Test that Medusa deck discard enumeration still works (deck-scoped questions)."""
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
    
    # Test case: deck enumeration question that should still work
    question = "Which cards in Medusa's deck discard cards?"
    game = "unmatched"
    
    # Call handle_ask
    request = AskRequest(question=question, game=game, top_k=40)
    response = ask_service.handle_ask(request)
    
    # Assertions - enumeration should still work (not return IDK)
    assert not response.needs_clarification or response.answer.strip() != "I don't know from the provided sources.", \
        f"Expected enumeration answer, got IDK. Answer: {response.answer!r}"
    assert len(response.citations) >= 1, f"Expected at least 1 citation, got {len(response.citations)}"

