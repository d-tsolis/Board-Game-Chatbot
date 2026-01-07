"""Unmatched-specific chunking logic for UMDB pages."""

import hashlib
import json
import re

from ingestion.models import DocumentChunk


def process_unmatched_page(
    page: dict, index_in_pages: int, chunk_size: int, overlap: int, game: str
) -> list[DocumentChunk]:
    """
    Process a single page with Unmatched-specific logic.
    
    Handles UMDB detection, page_key extraction, single-chunk behavior,
    and Unmatched metadata extraction (entity_type, card_slug, set_slug, deck_slugs, etc.).
    
    Args:
        page: Page dict with keys: source_name, page_number, text
        index_in_pages: Index of this page in the pages list (for fallback page_key)
        chunk_size: Maximum characters per chunk (ignored for UMDB pages)
        overlap: Number of characters to overlap (ignored for UMDB pages)
        game: Game identifier (should be "unmatched")
        
    Returns:
        List of DocumentChunk objects for this page
    """
    source_name = page["source_name"]
    page_number = page["page_number"]
    text = page["text"]
    
    # Determine if this is a UMDB page (ONLY check source_name prefix)
    is_umdb = str(source_name).startswith("UMDB ")
    
    # Extract page_key based on page type
    if is_umdb:
        # Extract stable page_key from the first line of page text
        first_line = text.split("\n")[0] if text else ""
        # Look for pattern: [UMDB_CARD id=umdb:card:<slug> slug=...] or [UMDB_SET id=umdb:set:<slug> slug=...]
        match = re.search(r'id=([^\s\]]+)', first_line)
        if match:
            page_key = f"umdb:{match.group(1)}"
        else:
            # Fallback if parsing fails
            page_key = f"umdb:{source_name}:idx:{index_in_pages}"
    else:
        page_key = f"pdf:{source_name}:{page_number}"
    
    # Chunk the page text
    if is_umdb:
        # For UMDB pages, each page becomes exactly one chunk (no splitting, no overlap)
        text_chunks = [text] if text and text.strip() else []
    else:
        # For PDF pages, use generic chunking (import here to avoid circular dependency)
        from ingestion.chunking import chunk_text
        text_chunks = chunk_text(text, chunk_size, overlap)
    
    chunks = []
    
    # Create DocumentChunk for each text chunk
    for chunk_index, chunk_text_content in enumerate(text_chunks):
        # Generate chunk ID from page_key + chunk_index
        base = f"{page_key}:{chunk_index}"
        chunk_id = "chunk_" + hashlib.sha1(base.encode("utf-8")).hexdigest()[:12]
        
        metadata = {
            "source_type": "umdb" if is_umdb else "pdf",
            "source_name": source_name,
            "page": page_number,
            "chunk_index": chunk_index,
            "game": game,
            "page_key": page_key,  # Include for debugging
        }
        
        # Extract additional metadata for UMDB cards and sets
        if is_umdb and chunk_text_content:
            # Check if this is a card or set by looking at the header
            first_line = chunk_text_content.split("\n")[0] if chunk_text_content else ""
            is_card = "UMDB_CARD" in first_line
            is_set = "UMDB_SET" in first_line
            
            if is_card:
                metadata["entity_type"] = "card"
                
                # Extract card_slug from header: [UMDB_CARD id=umdb:card:<slug> slug=<slug>]
                card_slug_match = re.search(r'slug=([^\s\]]+)', first_line)
                if card_slug_match:
                    metadata["card_slug"] = card_slug_match.group(1)
                
                # Extract card_title from "Title:" line
                for line in chunk_text_content.split("\n"):
                    title_match = re.search(r'^Title:\s*(.+)$', line)
                    if title_match:
                        metadata["card_title"] = title_match.group(1).strip()
                        break
                
                # Extract deck_slugs from Deck/Hero: lines containing (slug=...)
                deck_slugs = []
                for line in chunk_text_content.split("\n"):
                    # Look for Deck/Hero: lines with slug= in parentheses
                    deck_match = re.search(r'Deck/Hero:.*?\(slug=([^\)]+)\)', line, re.IGNORECASE)
                    if deck_match:
                        deck_slug = deck_match.group(1).strip()
                        if deck_slug and deck_slug not in deck_slugs:
                            deck_slugs.append(deck_slug)
                
                # Store deck_slugs as list (Postgres JSONB stores as array)
                if deck_slugs:
                    metadata["deck_slugs"] = deck_slugs
                    # Set scope_key to primary deck slug (first in list) for Postgres column filtering
                    metadata["scope_key"] = deck_slugs[0]
            
            elif is_set:
                metadata["entity_type"] = "set"
                
                # Extract set_slug from header: [UMDB_SET id=umdb:set:<slug> slug=<slug>]
                set_slug_match = re.search(r'slug=([^\s\]]+)', first_line)
                if set_slug_match:
                    metadata["set_slug"] = set_slug_match.group(1)
                
                # Extract set_title from "Set:" line
                for line in chunk_text_content.split("\n"):
                    set_title_match = re.search(r'^Set:\s*(.+)$', line)
                    if set_title_match:
                        metadata["set_title"] = set_title_match.group(1).strip()
                        break
        
        chunk = DocumentChunk(
            id=chunk_id,
            text=chunk_text_content,
            metadata=metadata,
        )
        
        chunks.append(chunk)
    
    return chunks

