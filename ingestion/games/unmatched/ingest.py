"""Unmatched-specific ingestion logic."""

import argparse
import json
import logging
from pathlib import Path
from typing import Any

from ingestion.games.unmatched.settings import RAW_UNMATCHED_DIR
from ingestion.sources.pdf_rules import load_all_rule_pdfs
from ingestion.games.unmatched.umdb_ingest import load_umdb_pages
from ingestion.vectorstore import get_collection

logger = logging.getLogger(__name__)

# Derive project root (repo root) for UMDB cache directory
_project_root = Path(__file__).parent.parent.parent.parent.resolve()
UMDB_CACHE_DIR = _project_root / "data" / "raw" / "unmatched" / "umdb"


def add_cli_arguments(parser: argparse.ArgumentParser) -> None:
    """
    Add Unmatched-specific CLI arguments to the parser.
    
    Args:
        parser: argparse.ArgumentParser instance
    """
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


def ingest_sources(args: Any) -> tuple[list[dict], dict]:
    """
    Load Unmatched-specific sources (PDFs + optionally UMDB).
    
    Args:
        args: Parsed argparse namespace with:
            - with_umdb: bool - Include UMDB pages
            - refresh_umdb: bool - Force API fetch before loading UMDB pages
    
    Returns:
        Tuple of (pages_list, stats_dict) where:
            - pages_list: List of page dicts with keys: source_name, page_number, text
            - stats_dict: Dictionary with statistics about loaded pages
    """
    # If --refresh-umdb is given, it implies --with-umdb
    if args.refresh_umdb:
        args.with_umdb = True
    
    # Step 1: Load PDFs
    logger.info(f"Loading PDFs from: {RAW_UNMATCHED_DIR}")
    pdf_pages = load_all_rule_pdfs(RAW_UNMATCHED_DIR)
    
    # Step 2: Load UMDB pages if requested
    umdb_pages = []
    if args.with_umdb or args.refresh_umdb:
        logger.info(f"Loading UMDB pages from cache: {UMDB_CACHE_DIR}")
        umdb_pages = load_umdb_pages(UMDB_CACHE_DIR, refresh=args.refresh_umdb)
    
    # Step 3: Combine pages
    all_pages = pdf_pages + umdb_pages
    
    # Step 4: Calculate statistics
    unique_pdfs = set(page["source_name"] for page in pdf_pages)
    
    stats = {
        "unique_pdfs": len(unique_pdfs),
        "pdf_pages": len(pdf_pages),
        "umdb_pages": len(umdb_pages),
        "total_pages": len(all_pages),
    }
    
    # Add UMDB breakdown if UMDB pages exist
    if umdb_pages:
        umdb_card_pages = [p for p in umdb_pages if p["source_name"] == "UMDB /api/db/cards (cached)"]
        umdb_set_pages = [p for p in umdb_pages if p["source_name"] == "UMDB /api/db/sets (cached)"]
        stats["umdb_card_pages"] = len(umdb_card_pages)
        stats["umdb_set_pages"] = len(umdb_set_pages)
    
    # Step 5: Log statistics
    logger.info(f"Loaded {stats['unique_pdfs']} PDF(s) with {stats['pdf_pages']} PDF page(s)")
    
    if umdb_pages:
        logger.info(f"Loaded {stats['umdb_pages']} UMDB page(s) ({stats['umdb_card_pages']} cards, {stats['umdb_set_pages']} sets)")
    
    logger.info(f"Total pages: {stats['total_pages']}")
    
    return all_pages, stats


def log_sanity_checks() -> None:
    """
    Perform and log ingestion-time sanity checks for UMDB chunks.
    
    Checks:
    - Total UMDB chunks with source_type='umdb'
    - UMDB chunks with entity_type='card'
    - UMDB cards with deck_slugs containing 'medusa'
    """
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


def format_final_summary(stats: dict, chunks_created: int, chunks_embedded: int, final_count: int) -> None:
    """
    Format and log final ingestion summary with Unmatched-specific details.
    
    Args:
        stats: Statistics dictionary from ingest_sources()
        chunks_created: Number of chunks created
        chunks_embedded: Number of chunks embedded
        final_count: Final collection count
    """
    logger.info(f"\n=== Ingestion Complete ===")
    logger.info(f"Summary:")
    logger.info(f"  PDFs loaded: {stats['unique_pdfs']}")
    logger.info(f"  PDF pages loaded: {stats['pdf_pages']}")
    if stats.get('umdb_pages', 0) > 0:
        logger.info(f"  UMDB pages loaded: {stats['umdb_pages']} ({stats['umdb_card_pages']} cards, {stats['umdb_set_pages']} sets)")
    logger.info(f"  Total pages loaded: {stats['total_pages']}")
    logger.info(f"  Chunks created: {chunks_created}")
    logger.info(f"  Chunks embedded: {chunks_embedded}")
    logger.info(f"  Final collection count: {final_count}")


def format_dry_run_summary(stats: dict, chunks_created: int) -> None:
    """
    Format and log dry-run summary with Unmatched-specific details.
    
    Args:
        stats: Statistics dictionary from ingest_sources()
        chunks_created: Number of chunks created
    """
    logger.info("\n=== DRY RUN MODE ===")
    logger.info(f"Summary:")
    logger.info(f"  PDFs loaded: {stats['unique_pdfs']}")
    logger.info(f"  PDF pages loaded: {stats['pdf_pages']}")
    if stats.get('umdb_pages', 0) > 0:
        logger.info(f"  UMDB pages loaded: {stats['umdb_pages']} ({stats['umdb_card_pages']} cards, {stats['umdb_set_pages']} sets)")
    logger.info(f"  Total pages loaded: {stats['total_pages']}")
    logger.info(f"  Chunks created: {chunks_created}")
    logger.info("Dry run complete. No embeddings or database writes performed.")

