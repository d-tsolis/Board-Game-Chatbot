"""Smoke test script to sanity-check retrieval from Chroma."""

import argparse
import sys
from pathlib import Path

# Add project root to path when running as script
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from ingestion.embeddings import embed_query
from ingestion.vectorstore import count, get_collection


def main():
    parser = argparse.ArgumentParser(description="Query Chroma collection")
    parser.add_argument(
        "--query",
        type=str,
        default="How many actions do I take on my turn?",
        help="Query string to search for",
    )
    args = parser.parse_args()

    # Check if collection is empty
    if count() == 0:
        print("Collection is empty. Please run: python -m ingestion.ingest --reset")
        return

    # Embed the query
    query_embedding = embed_query(args.query)

    # Get collection and query
    collection = get_collection()
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=5,
    )

    # Print results
    print(f"\nQuery: {args.query}\n")
    print("Results:")
    print("-" * 80)

    if not results["ids"] or not results["ids"][0]:
        print("No results found.")
        return

    ids = results["ids"][0]
    documents = results["documents"][0]
    metadatas = results["metadatas"][0]
    distances = results["distances"][0]

    for rank, (id_val, doc, metadata, distance) in enumerate(
        zip(ids, documents, metadatas, distances), start=1
    ):
        source_name = metadata.get("source_name", "N/A")
        page = metadata.get("page", "N/A")
        chunk_preview = doc[:250] + ("..." if len(doc) > 250 else "")

        print(f"\nRank: {rank}")
        print(f"Distance: {distance:.4f}")
        print(f"Source: {source_name}")
        print(f"Page: {page}")
        print(f"Chunk: {chunk_preview}")


if __name__ == "__main__":
    main()

