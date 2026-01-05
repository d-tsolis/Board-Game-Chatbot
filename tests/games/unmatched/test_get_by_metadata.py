"""Minimal smoke test for get_by_metadata with multi-field filters."""

import sys
from pathlib import Path

# Add project root to path when running as script
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from backend.app.storage.chroma_vector_store import ChromaVectorStore


def main():
    """Test get_by_metadata with multi-field where clause."""
    print("Testing get_by_metadata with multi-field filters...")
    
    vector_store = ChromaVectorStore()
    
    # Test case: where clause with multiple fields (the problematic case)
    try:
        chunks = vector_store.get_by_metadata(
            game="unmatched",
            where={"source_type": "umdb", "entity_type": "card"},
            limit=10
        )
        print(f"✓ Success! Retrieved {len(chunks)} chunks")
        print(f"  No exceptions raised - where clause conversion works correctly")
        
        # Print first chunk metadata if available
        if chunks:
            print(f"\n  First chunk metadata: {chunks[0].metadata}")
        
        return 0
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())

