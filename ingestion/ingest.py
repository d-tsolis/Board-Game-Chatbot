"""MVP ingestion runner for board game rules chatbot.

Loads PDFs, chunks them, embeds, and stores in Chroma vector store.
"""

import argparse
import logging
from pathlib import Path

from ingestion.chunking import chunk_pages
from ingestion.embeddings import embed_texts
from ingestion.settings import CHUNK_OVERLAP, CHUNK_SIZE, RAW_UNMATCHED_DIR
from ingestion.sources.pdf_rules import load_all_rule_pdfs
from ingestion.vectorstore import count, reset_collection, upsert_chunks

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def print_sample_chunks(chunks, num_samples: int = 3):
    """Print sample chunks with metadata and first 200 characters of text."""
    logger.info(f"\n{'='*60}")
    logger.info(f"Sample chunks (showing {min(num_samples, len(chunks))} of {len(chunks)}):")
    logger.info(f"{'='*60}")
    
    for i, chunk in enumerate(chunks[:num_samples], 1):
        logger.info(f"\n--- Chunk {i} ---")
        logger.info(f"ID: {chunk.id}")
        logger.info(f"Metadata: {chunk.metadata}")
        text_preview = chunk.text[:200]
        if len(chunk.text) > 200:
            text_preview += "..."
        logger.info(f"Text (first 200 chars): {text_preview}")
    
    logger.info(f"\n{'='*60}\n")


def main():
    """Main ingestion pipeline."""
    parser = argparse.ArgumentParser(
        description="MVP ingestion runner for board game rules chatbot"
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Reset the Chroma collection before ingestion",
    )
    parser.add_argument(
        "--limit-pages",
        type=int,
        default=None,
        metavar="N",
        help="Only process first N pages total (for fast iteration)",
    )
    parser.add_argument(
        "--limit-chunks",
        type=int,
        default=None,
        metavar="N",
        help="Only embed+upsert first N chunks (for fast iteration)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Do extraction+chunking only; print counts, do not embed or write to DB",
    )
    parser.add_argument(
        "--show-samples",
        action="store_true",
        help="Print 3 sample chunks (metadata + first 200 chars) before embedding",
    )
    
    args = parser.parse_args()
    
    # Step 1: Load PDF pages
    logger.info(f"Loading PDFs from: {RAW_UNMATCHED_DIR}")
    all_pages = load_all_rule_pdfs(RAW_UNMATCHED_DIR)
    
    if not all_pages:
        logger.warning("No pages loaded. Exiting.")
        return
    
    # Count unique PDFs
    unique_pdfs = set(page["source_name"] for page in all_pages)
    logger.info(f"Loaded {len(unique_pdfs)} PDF(s) with {len(all_pages)} total page(s)")
    
    # Apply page limit if specified
    if args.limit_pages is not None:
        original_count = len(all_pages)
        all_pages = all_pages[:args.limit_pages]
        logger.info(f"Limited to first {len(all_pages)} page(s) (from {original_count})")
    
    # Step 2: Chunk pages
    logger.info(f"\nChunking pages with CHUNK_SIZE={CHUNK_SIZE}, CHUNK_OVERLAP={CHUNK_OVERLAP}")
    chunks = chunk_pages(all_pages, CHUNK_SIZE, CHUNK_OVERLAP)
    logger.info(f"Created {len(chunks)} chunk(s) from {len(all_pages)} page(s)")
    
    # Apply chunk limit if specified
    if args.limit_chunks is not None:
        original_count = len(chunks)
        chunks = chunks[:args.limit_chunks]
        logger.info(f"Limited to first {len(chunks)} chunk(s) (from {original_count})")
    
    # Show samples if requested
    if args.show_samples and chunks:
        print_sample_chunks(chunks, num_samples=3)
    
    # Dry run: exit early without embedding or writing
    if args.dry_run:
        logger.info("\n=== DRY RUN MODE ===")
        logger.info(f"Summary:")
        logger.info(f"  PDFs loaded: {len(unique_pdfs)}")
        logger.info(f"  Pages loaded: {len(all_pages)}")
        logger.info(f"  Chunks created: {len(chunks)}")
        logger.info("Dry run complete. No embeddings or database writes performed.")
        return
    
    # Step 3: Reset collection if requested
    if args.reset:
        logger.info("Resetting Chroma collection...")
        reset_collection()
    
    # Step 4: Embed chunks
    logger.info(f"\nEmbedding {len(chunks)} chunk(s)...")
    chunk_texts = [chunk.text for chunk in chunks]
    embeddings = embed_texts(chunk_texts)
    logger.info(f"Embedded {len(embeddings)} chunk(s)")
    
    # Step 5: Upsert into Chroma
    logger.info(f"\nUpserting {len(chunks)} chunk(s) into Chroma...")
    upsert_chunks(chunks, embeddings)
    
    # Step 6: Print final collection count
    final_count = count()
    logger.info(f"\n=== Ingestion Complete ===")
    logger.info(f"Summary:")
    logger.info(f"  PDFs loaded: {len(unique_pdfs)}")
    logger.info(f"  Pages loaded: {len(all_pages)}")
    logger.info(f"  Chunks created: {len(chunks)}")
    logger.info(f"  Chunks embedded: {len(embeddings)}")
    logger.info(f"  Final collection count: {final_count}")


# TODO: Implement UMDB ingestion here (not in MVP scope)


if __name__ == "__main__":
    main()

