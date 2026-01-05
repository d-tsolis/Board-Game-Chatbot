"""MVP ingestion runner for board game rules chatbot.

Loads PDFs, chunks them, embeds, and stores in Chroma vector store.
"""

import argparse
import logging
from pathlib import Path

from ingestion.chunking import chunk_pages
from ingestion.embeddings import embed_texts
from ingestion.settings import CHROMA_DIR, CHUNK_OVERLAP, CHUNK_SIZE, RAW_UNMATCHED_DIR
from ingestion.sources.pdf_rules import load_all_rule_pdfs
from ingestion.sources.umdb_stub import load_umdb_pages
from ingestion.vectorstore import count, get_collection, reset_collection, upsert_chunks

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Derive project root (repo root) for UMDB cache directory
_project_root = Path(__file__).parent.parent.resolve()
UMDB_CACHE_DIR = _project_root / "data" / "raw" / "unmatched" / "umdb"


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
    parser.add_argument(
        "--with-umdb",
        action="store_true",
        help="Include UMDB pages in ingestion",
    )
    parser.add_argument(
        "--refresh-umdb",
        action="store_true",
        help="Force API fetch before loading UMDB pages (implies --with-umdb)",
    )
    
    args = parser.parse_args()
    
    # If --refresh-umdb is given, it implies --with-umdb
    if args.refresh_umdb:
        args.with_umdb = True
    
    # Skip if already ingested (unless dry-run or reset)
    if not args.dry_run:
        if not args.reset and CHROMA_DIR.exists() and any(CHROMA_DIR.iterdir()):
            logger.info(f"Chroma directory already exists and is non-empty at {CHROMA_DIR}. Skipping ingestion (pass --reset to rebuild).")
            return
    
    # Step 1: Load pages
    logger.info(f"Loading PDFs from: {RAW_UNMATCHED_DIR}")
    pdf_pages = load_all_rule_pdfs(RAW_UNMATCHED_DIR)
    
    # Load UMDB pages if requested
    umdb_pages = []
    if args.with_umdb or args.refresh_umdb:
        logger.info(f"Loading UMDB pages from cache: {UMDB_CACHE_DIR}")
        umdb_pages = load_umdb_pages(UMDB_CACHE_DIR, refresh=args.refresh_umdb)
    
    # Combine pages
    all_pages = pdf_pages + umdb_pages
    
    if not all_pages:
        logger.warning("No pages loaded. Exiting.")
        return
    
    # Count and log separately
    unique_pdfs = set(page["source_name"] for page in pdf_pages)
    logger.info(f"Loaded {len(unique_pdfs)} PDF(s) with {len(pdf_pages)} PDF page(s)")
    
    if umdb_pages:
        umdb_card_pages = [p for p in umdb_pages if p["source_name"] == "UMDB /api/db/cards (cached)"]
        umdb_set_pages = [p for p in umdb_pages if p["source_name"] == "UMDB /api/db/sets (cached)"]
        logger.info(f"Loaded {len(umdb_pages)} UMDB page(s) ({len(umdb_card_pages)} cards, {len(umdb_set_pages)} sets)")
    
    logger.info(f"Total pages: {len(all_pages)}")
    
    # Apply page limit if specified (after combining sources)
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
        logger.info(f"  PDF pages loaded: {len(pdf_pages)}")
        if umdb_pages:
            umdb_card_pages = [p for p in umdb_pages if p["source_name"] == "UMDB /api/db/cards (cached)"]
            umdb_set_pages = [p for p in umdb_pages if p["source_name"] == "UMDB /api/db/sets (cached)"]
            logger.info(f"  UMDB pages loaded: {len(umdb_pages)} ({len(umdb_card_pages)} cards, {len(umdb_set_pages)} sets)")
        logger.info(f"  Total pages loaded: {len(all_pages)}")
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
    
    # Step 5.5: Ingestion-time sanity logging for UMDB chunks
    import json
    collection = get_collection()
    umdb_chunks_result = collection.get(where={"source_type": "umdb"}, limit=10000)
    umdb_total = len(umdb_chunks_result["ids"]) if umdb_chunks_result.get("ids") else 0
    
    # Count UMDB chunks with entity_type="card" and deck_slugs containing "medusa" (Python-side filtering)
    umdb_card_count = 0
    umdb_medusa_count = 0
    if umdb_chunks_result.get("metadatas"):
        for metadata in umdb_chunks_result["metadatas"]:
            if metadata.get("entity_type") == "card":
                umdb_card_count += 1
                
                # Check if deck_slugs contains "medusa" (handle JSON string format)
                deck_slugs = metadata.get("deck_slugs")
                if deck_slugs:
                    # deck_slugs is stored as JSON string
                    if isinstance(deck_slugs, str):
                        try:
                            deck_slugs_list = json.loads(deck_slugs)
                        except (json.JSONDecodeError, ValueError):
                            deck_slugs_list = []
                    else:
                        # Fallback: if it's already a list (shouldn't happen but be safe)
                        deck_slugs_list = deck_slugs if isinstance(deck_slugs, list) else []
                    
                    if "medusa" in deck_slugs_list:
                        umdb_medusa_count += 1
    
    logger.info(f"[INGESTION_SANITY] UMDB chunks with source_type='umdb': {umdb_total}")
    logger.info(f"[INGESTION_SANITY] UMDB chunks with entity_type='card': {umdb_card_count}")
    logger.info(f"[INGESTION_SANITY] UMDB cards with deck_slugs containing 'medusa': {umdb_medusa_count}")
    
    # Step 6: Print final collection count
    final_count = count()
    logger.info(f"\n=== Ingestion Complete ===")
    logger.info(f"Summary:")
    logger.info(f"  PDFs loaded: {len(unique_pdfs)}")
    logger.info(f"  PDF pages loaded: {len(pdf_pages)}")
    if umdb_pages:
        umdb_card_pages = [p for p in umdb_pages if p["source_name"] == "UMDB /api/db/cards (cached)"]
        umdb_set_pages = [p for p in umdb_pages if p["source_name"] == "UMDB /api/db/sets (cached)"]
        logger.info(f"  UMDB pages loaded: {len(umdb_pages)} ({len(umdb_card_pages)} cards, {len(umdb_set_pages)} sets)")
    logger.info(f"  Total pages loaded: {len(all_pages)}")
    logger.info(f"  Chunks created: {len(chunks)}")
    logger.info(f"  Chunks embedded: {len(embeddings)}")
    logger.info(f"  Final collection count: {final_count}")


if __name__ == "__main__":
    main()

