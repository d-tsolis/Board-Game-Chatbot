"""Regression test for AskService deck-scope guardrail fix.

Tests that PDF-based answers are not incorrectly blocked by deck-scope guardrail.
Specifically:
1. Shredder foot soldiers question should return at least 1 citation from a PDF (source_type/pdf)
2. Medusa deck discard enumeration still works (deck-scoped questions still work)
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
from backend.app.services.ask_service import AskService
from backend.app.schemas import AskRequest


def test_shredder_pdf_answer():
    """Test that Shredder question returns PDF citations (not blocked by guardrail)."""
    print("Testing: Shredder foot soldiers question returns PDF answer...")
    print("=" * 80)
    
    # Initialize services
    embedding_provider = EmbeddingProvider()
    vector_store = ChromaVectorStore()
    retrieval_engine = RetrievalEngine(
        embedding_provider=embedding_provider,
        vector_store=vector_store
    )
    ask_service = AskService(retrieval_engine=retrieval_engine)
    
    # Test case: question that detects deck slug but should be answered from PDFs
    question = "Can i pass through shredder's foot soldiers if used as a hero without boosting?"
    game = "unmatched"
    
    print(f"\nQuestion: {question!r}")
    print(f"Game: {game}")
    
    try:
        # Call handle_ask
        request = AskRequest(question=question, game=game)
        response = ask_service.handle_ask(request)
        
        print(f"\nResponse:")
        print(f"  Answer: {response.answer[:200]}...")
        print(f"  Citations: {len(response.citations)}")
        print(f"  Needs clarification: {response.needs_clarification}")
        
        # Assertions
        assert not response.needs_clarification or response.answer.strip() != "I don't know from the provided sources.", \
            f"Expected answer, got IDK. Answer: {response.answer!r}"
        assert len(response.citations) >= 1, f"Expected at least 1 citation, got {len(response.citations)}"
        
        # Check that at least one citation is from a PDF (source doesn't start with "UMDB")
        pdf_citations = [c for c in response.citations if not c.source.startswith("UMDB")]
        assert len(pdf_citations) >= 1, \
            f"Expected at least 1 PDF citation, got {len(pdf_citations)}. Sources: {[c.source for c in response.citations]}"
        
        print(f"\n✓ All assertions passed!")
        print(f"  - Answer is not IDK")
        print(f"  - Retrieved {len(response.citations)} citation(s)")
        print(f"  - Found {len(pdf_citations)} PDF citation(s)")
        
        # Print sample citation info
        if pdf_citations:
            first_pdf = pdf_citations[0]
            print(f"\n  First PDF citation:")
            print(f"    source: {first_pdf.source}")
            print(f"    page: {first_pdf.page}")
        
        return True
        
    except AssertionError as e:
        print(f"\n✗ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False
    except Exception as e:
        print(f"\n✗ Error during test: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_medusa_deck_enumeration():
    """Test that Medusa deck discard enumeration still works (deck-scoped questions)."""
    print("\n\nTesting: Medusa deck discard enumeration still works...")
    print("=" * 80)
    
    # Initialize services
    embedding_provider = EmbeddingProvider()
    vector_store = ChromaVectorStore()
    retrieval_engine = RetrievalEngine(
        embedding_provider=embedding_provider,
        vector_store=vector_store
    )
    ask_service = AskService(retrieval_engine=retrieval_engine)
    
    # Test case: deck enumeration question that should still work
    question = "Which cards in Medusa's deck discard cards?"
    game = "unmatched"
    
    print(f"\nQuestion: {question!r}")
    print(f"Game: {game}")
    
    try:
        # Call handle_ask
        request = AskRequest(question=question, game=game, top_k=40)
        response = ask_service.handle_ask(request)
        
        print(f"\nResponse:")
        print(f"  Answer: {response.answer[:200]}...")
        print(f"  Citations: {len(response.citations)}")
        print(f"  Needs clarification: {response.needs_clarification}")
        
        # Assertions - enumeration should still work (not return IDK)
        assert not response.needs_clarification or response.answer.strip() != "I don't know from the provided sources.", \
            f"Expected enumeration answer, got IDK. Answer: {response.answer!r}"
        assert len(response.citations) >= 1, f"Expected at least 1 citation, got {len(response.citations)}"
        
        print(f"\n✓ All assertions passed!")
        print(f"  - Answer is not IDK (enumeration works)")
        print(f"  - Retrieved {len(response.citations)} citation(s)")
        
        return True
        
    except AssertionError as e:
        print(f"\n✗ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False
    except Exception as e:
        print(f"\n✗ Error during test: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_regression_ask_service_deck_guardrail():
    """Run all regression tests for AskService deck guardrail fix."""
    print("Regression test: AskService deck-scope guardrail fix")
    print("=" * 80)
    
    results = []
    
    # Test 1: Shredder PDF answer
    results.append(("Shredder PDF answer", test_shredder_pdf_answer()))
    
    # Test 2: Medusa deck enumeration
    results.append(("Medusa deck enumeration", test_medusa_deck_enumeration()))
    
    # Summary
    print("\n\n" + "=" * 80)
    print("Test Summary:")
    print("=" * 80)
    
    all_passed = True
    for test_name, passed in results:
        status = "✓ PASSED" if passed else "✗ FAILED"
        print(f"  {status}: {test_name}")
        if not passed:
            all_passed = False
    
    if all_passed:
        print("\n✓ All regression tests passed!")
        return 0
    else:
        print("\n✗ Some regression tests failed!")
        return 1


if __name__ == "__main__":
    exit_code = test_regression_ask_service_deck_guardrail()
    sys.exit(exit_code)

