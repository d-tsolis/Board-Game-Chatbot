"""Regression test for deck intent classification fix.

Tests that general rulebook questions with possessive names (like "Shredder's foot soldiers")
are answered from PDF chunks even when a deck slug is detected, rather than hard-failing
when no deck-matching UMDB chunks are found.
"""

import sys
from pathlib import Path

# Add project root to path when running as script
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from backend.app.providers.embedding_provider import EmbeddingProvider
from backend.app.storage.chroma_vector_store import ChromaVectorStore
from backend.app.services.retrieval_engine import RetrievalEngine
from backend.app.games.registry import get_adapter
from backend.app.utils import normalize_game_id


def test_regression_deck_intent():
    """Test that rulebook questions are answered even when deck slug is detected."""
    print("Testing regression: deck intent classification...")
    print("=" * 80)
    
    # Initialize services
    embedding_provider = EmbeddingProvider()
    vector_store = ChromaVectorStore()
    retrieval_engine = RetrievalEngine(
        embedding_provider=embedding_provider,
        vector_store=vector_store
    )
    
    # Test case: question that detects deck slug but should be answered from PDFs
    question = "Can i pass through shredder's foot soldiers if used as a hero without boosting?"
    game = "unmatched"
    normalized_game = normalize_game_id(game)
    
    print(f"\nQuestion: {question!r}")
    print(f"Game: {game}")
    
    try:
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
        
        print(f"\nResults:")
        print(f"  Chunks returned: {len(chunks)}")
        print(f"  Citations returned: {len(citations)}")
        
        # Assertions
        assert len(chunks) >= 1, f"Expected at least 1 chunk, got {len(chunks)}"
        assert len(citations) >= 1, f"Expected at least 1 citation, got {len(citations)}"
        
        # Check that at least one chunk has source_type="pdf"
        pdf_chunks = [chunk for chunk in chunks if chunk.metadata.get("source_type") == "pdf"]
        assert len(pdf_chunks) >= 1, f"Expected at least 1 PDF chunk, got {len(pdf_chunks)}. Chunk source_types: {[chunk.metadata.get('source_type') for chunk in chunks]}"
        
        print(f"\n✓ All assertions passed!")
        print(f"  - Retrieved {len(chunks)} chunk(s)")
        print(f"  - Retrieved {len(citations)} citation(s)")
        print(f"  - Found {len(pdf_chunks)} PDF chunk(s)")
        
        # Print sample chunk info
        if chunks:
            first_chunk = chunks[0]
            source_type = first_chunk.metadata.get("source_type", "unknown")
            source_name = first_chunk.metadata.get("source_name") or first_chunk.metadata.get("source", "unknown")
            print(f"\n  First chunk:")
            print(f"    source_type: {source_type}")
            print(f"    source_name: {source_name}")
            print(f"    preview: {first_chunk.text[:200]}...")
        
        return 0
        
    except AssertionError as e:
        print(f"\n✗ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return 1
    except Exception as e:
        print(f"\n✗ Error during test: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(test_regression_deck_intent())

