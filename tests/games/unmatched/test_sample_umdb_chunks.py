"""Dev script to sample 3 stored UMDB chunks and print their metadata keys."""

import sys
from pathlib import Path

# Add project root to path when running as script
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from ingestion.vectorstore import count, get_collection


def main():
    """Sample 3 stored UMDB chunks and print their metadata keys."""
    print("Sampling 3 stored UMDB chunks...")
    print("=" * 80)
    
    # Check if collection is empty
    if count() == 0:
        print("Collection is empty. Please run: python -m ingestion.ingest --reset --with-umdb")
        return 1
    
    # Get collection and query for UMDB chunks
    collection = get_collection()
    results = collection.get(
        where={"source_type": "umdb"},
        limit=3
    )
    
    # Handle empty results
    if not results.get("ids") or len(results["ids"]) == 0:
        print("No UMDB chunks found in collection.")
        print("Please run: python -m ingestion.ingest --reset --with-umdb")
        return 1
    
    # Extract results
    ids = results["ids"]
    documents = results["documents"]
    metadatas = results["metadatas"]
    
    # Print metadata for each chunk
    for i, (chunk_id, doc, metadata) in enumerate(zip(ids, documents, metadatas), 1):
        print(f"\n--- UMDB Chunk {i} ---")
        print(f"chunk_id: {chunk_id}")
        print(f"\nMetadata keys: {sorted(metadata.keys())}")
        print(f"\nMetadata:")
        for key, value in sorted(metadata.items()):
            # Truncate long values for readability
            value_str = str(value)
            if len(value_str) > 100:
                value_str = value_str[:100] + "..."
            print(f"  {key}: {value_str}")
        print(f"\nText preview (first 200 chars):")
        print(f"  {doc[:200]}...")
        print("-" * 80)
    
    print(f"\nTotal UMDB chunks sampled: {len(ids)}")
    print(f"Total chunks in collection: {count()}")
    
    return 0


if __name__ == "__main__":
    sys.exit(main())

