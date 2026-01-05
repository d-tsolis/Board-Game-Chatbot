"""MVP ingestion runner for board game rules chatbot.

Loads game-specific sources, chunks them, embeds, and stores in Chroma vector store.
"""

import argparse
import logging

from ingestion.chunking import chunk_pages
from ingestion.embeddings import embed_texts
from ingestion.settings import CHROMA_DIR, CHUNK_OVERLAP, CHUNK_SIZE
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


def _get_game_adapter(game: str):
    """
    Resolve game-specific ingestion adapter.
    
    Args:
        game: Game identifier (e.g., "unmatched")
        
    Returns:
        Game adapter module with ingest_sources() and other helper functions
        
    Raises:
        ImportError: If game adapter cannot be imported
        AttributeError: If game adapter doesn't have required functions
    """
    if game == "unmatched":
        from ingestion.games.unmatched import ingest as adapter
        return adapter
    else:
        raise ValueError(f"Unknown game: {game}. Supported games: unmatched")


def main():
    """Main ingestion pipeline."""
    parser = argparse.ArgumentParser(
        description="MVP ingestion runner for board game rules chatbot"
    )
    parser.add_argument(
        "--game",
        type=str,
        default="unmatched",
        help="Game identifier (default: unmatched)",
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
    
    # Parse args first to get --game (using parse_known_args to allow game-specific args)
    args, unknown = parser.parse_known_args()
    
    # Resolve game adapter
    try:
        adapter = _get_game_adapter(args.game)
    except (ImportError, ValueError) as e:
        logger.error(f"Failed to load game adapter for '{args.game}': {e}")
        return
    
    # Add game-specific CLI arguments
    if hasattr(adapter, 'add_cli_arguments'):
        adapter.add_cli_arguments(parser)
        # Re-parse with all arguments (known + game-specific)
        import sys
        args = parser.parse_args(sys.argv[1:])
    
    # Skip if already ingested (unless dry-run or reset)
    if not args.dry_run:
        if not args.reset and CHROMA_DIR.exists() and any(CHROMA_DIR.iterdir()):
            logger.info(f"Chroma directory already exists and is non-empty at {CHROMA_DIR}. Skipping ingestion (pass --reset to rebuild).")
            return
    
    # Step 1: Load pages via game adapter
    try:
        all_pages, stats = adapter.ingest_sources(args)
    except Exception as e:
        logger.error(f"Failed to load sources: {e}")
        return
    
    if not all_pages:
        logger.warning("No pages loaded. Exiting.")
        return
    
    # Apply page limit if specified
    if args.limit_pages is not None:
        original_count = len(all_pages)
        all_pages = all_pages[:args.limit_pages]
        logger.info(f"Limited to first {len(all_pages)} page(s) (from {original_count})")
    
    # Step 2: Chunk pages
    logger.info(f"\nChunking pages with CHUNK_SIZE={CHUNK_SIZE}, CHUNK_OVERLAP={CHUNK_OVERLAP}")
    chunks = chunk_pages(all_pages, CHUNK_SIZE, CHUNK_OVERLAP, game=args.game)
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
        if hasattr(adapter, 'format_dry_run_summary'):
            adapter.format_dry_run_summary(stats, len(chunks))
        else:
            logger.info("\n=== DRY RUN MODE ===")
            logger.info(f"Summary:")
            logger.info(f"  Total pages loaded: {stats.get('total_pages', len(all_pages))}")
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
    
    # Step 5.5: Game-specific sanity checks
    if hasattr(adapter, 'log_sanity_checks'):
        adapter.log_sanity_checks()
    
    # Step 6: Print final summary
    final_count = count()
    if hasattr(adapter, 'format_final_summary'):
        adapter.format_final_summary(stats, len(chunks), len(embeddings), final_count)
    else:
        logger.info(f"\n=== Ingestion Complete ===")
        logger.info(f"Summary:")
        logger.info(f"  Total pages loaded: {stats.get('total_pages', len(all_pages))}")
        logger.info(f"  Chunks created: {len(chunks)}")
        logger.info(f"  Chunks embedded: {len(embeddings)}")
        logger.info(f"  Final collection count: {final_count}")


if __name__ == "__main__":
    main()

