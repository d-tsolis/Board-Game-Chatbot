"""Text chunking for the ingestion pipeline (MVP)."""

import hashlib
import json
import re

from ingestion.models import DocumentChunk


def chunk_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    """
    Split text into chunks with paragraph-aware boundaries and overlap.
    
    Character-based chunking that prefers splitting on paragraph boundaries
    (blank lines). Packs paragraphs into chunks up to chunk_size, then applies
    overlap between consecutive chunks.
    
    Args:
        text: Input text to chunk
        chunk_size: Maximum characters per chunk
        overlap: Number of characters to overlap between consecutive chunks
        
    Returns:
        List of text chunks (no empty chunks)
    """
    if not text or not text.strip():
        return []
    
    # Split text into paragraphs (by blank lines)
    paragraphs = text.split("\n\n")
    
    # Filter out empty paragraphs
    paragraphs = [p.strip() for p in paragraphs if p.strip()]
    
    if not paragraphs:
        return []
    
    chunks = []
    current_chunk = ""
    
    for para in paragraphs:
        # If adding this paragraph would exceed chunk_size, finalize current chunk
        if current_chunk and len(current_chunk) + len("\n\n") + len(para) > chunk_size:
            # Save current chunk if it has content
            if current_chunk.strip():
                chunks.append(current_chunk.strip())
            
            # Start new chunk with overlap from previous chunk
            if chunks and overlap > 0:
                # Take last 'overlap' characters from previous chunk
                prev_chunk = chunks[-1]
                overlap_text = prev_chunk[-overlap:] if len(prev_chunk) > overlap else prev_chunk
                current_chunk = overlap_text + "\n\n" + para
            else:
                current_chunk = para
        else:
            # Add paragraph to current chunk
            if current_chunk:
                current_chunk += "\n\n" + para
            else:
                current_chunk = para
        
        # If current chunk exceeds chunk_size, split it further
        while len(current_chunk) > chunk_size:
            # Take first chunk_size characters
            chunk_to_add = current_chunk[:chunk_size]
            chunks.append(chunk_to_add.strip())
            
            # Remaining text becomes new chunk with overlap
            remaining = current_chunk[chunk_size:]
            if overlap > 0 and chunks:
                # Prepend overlap from the chunk we just added
                prev_chunk = chunks[-1]
                overlap_text = prev_chunk[-overlap:] if len(prev_chunk) > overlap else prev_chunk
                current_chunk = overlap_text + remaining
            else:
                current_chunk = remaining
    
    # Add final chunk if it has content
    if current_chunk and current_chunk.strip():
        chunks.append(current_chunk.strip())
    
    # Filter out any empty chunks (shouldn't happen, but be safe)
    return [chunk for chunk in chunks if chunk.strip()]


def chunk_pages(
    pages: list[dict], chunk_size: int, overlap: int, game: str = "unmatched"
) -> list[DocumentChunk]:
    """
    Chunk a list of pages into DocumentChunk objects.
    
    Args:
        pages: List of page dicts with keys: source_name, page_number, text
        chunk_size: Maximum characters per chunk
        overlap: Number of characters to overlap between consecutive chunks
        game: Game identifier (default: "unmatched")
        
    Returns:
        List of DocumentChunk objects with proper IDs and metadata
    """
    all_chunks = []
    
    for index_in_pages, page in enumerate(pages):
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
            text_chunks = chunk_text(text, chunk_size, overlap)
        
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
                    
                    # Store deck_slugs as JSON string (Chroma may drop list metadata)
                    # Retrieval code handles both JSON strings and lists
                    if deck_slugs:
                        metadata["deck_slugs"] = json.dumps(deck_slugs, ensure_ascii=False)
                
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
            
            all_chunks.append(chunk)
    
    # Duplicate ID guard: check for collisions before returning
    ids = [c.id for c in all_chunks]
    if len(ids) != len(set(ids)):
        # Find duplicates
        seen = set()
        duplicates = []
        for id_val in ids:
            if id_val in seen:
                if id_val not in duplicates:
                    duplicates.append(id_val)
            else:
                seen.add(id_val)
        raise ValueError(
            f"Duplicate chunk IDs detected! Found {len(duplicates)} duplicate ID(s). "
            f"First few duplicates: {duplicates[:5]}"
        )
    
    return all_chunks


if __name__ == "__main__":
    # Smoke test for chunking functionality
    from ingestion.settings import CHUNK_OVERLAP, CHUNK_SIZE, RAW_UNMATCHED_DIR
    from ingestion.sources.pdf_rules import load_all_rule_pdfs
    
    print(f"Loading first 2 pages from PDFs in: {RAW_UNMATCHED_DIR}")
    all_pages = load_all_rule_pdfs(RAW_UNMATCHED_DIR)
    
    # Take only first 2 pages
    first_two_pages = all_pages[:2]
    print(f"Using {len(first_two_pages)} page(s) for chunking test")
    
    print(f"\nChunking with CHUNK_SIZE={CHUNK_SIZE}, CHUNK_OVERLAP={CHUNK_OVERLAP}")
    chunks = chunk_pages(first_two_pages, CHUNK_SIZE, CHUNK_OVERLAP)
    
    print(f"\nTotal chunks created: {len(chunks)}")
    
    # Show first 3 chunks
    print("\nFirst 3 chunks:")
    for i, chunk in enumerate(chunks[:3], 1):
        print(f"\n--- Chunk {i} ---")
        print(f"ID: {chunk.id}")
        print(f"Metadata: {chunk.metadata}")
        print(f"Text (first 200 chars): {chunk.text[:200]}...")
