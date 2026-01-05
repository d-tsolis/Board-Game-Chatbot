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
    pages: list[dict], chunk_size: int, overlap: int, game: str
) -> list[DocumentChunk]:
    """
    Chunk a list of pages into DocumentChunk objects.
    
    Delegates to game-specific chunking if available, otherwise uses generic chunking.
    
    Args:
        pages: List of page dicts with keys: source_name, page_number, text
        chunk_size: Maximum characters per chunk
        overlap: Number of characters to overlap between consecutive chunks
        game: Game identifier
        
    Returns:
        List of DocumentChunk objects with proper IDs and metadata
    """
    # Try to delegate to game-specific chunking
    try:
        # Dynamic import: ingestion.games.{game}.chunking.process_{game}_page
        game_module_name = f"ingestion.games.{game}.chunking"
        process_func_name = f"process_{game}_page"
        
        game_chunking_module = __import__(game_module_name, fromlist=[process_func_name])
        process_page_func = getattr(game_chunking_module, process_func_name)
        
        # Use game-specific chunking
        all_chunks = []
        for index_in_pages, page in enumerate(pages):
            page_chunks = process_page_func(page, index_in_pages, chunk_size, overlap, game)
            all_chunks.extend(page_chunks)
        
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
    except (ImportError, AttributeError):
        # Fall back to generic chunking if game-specific chunking is not available
        pass
    
    # Generic chunking for other games
    all_chunks = []
    
    for index_in_pages, page in enumerate(pages):
        source_name = page["source_name"]
        page_number = page["page_number"]
        text = page["text"]
        
        # Extract page_key for generic pages
        page_key = f"pdf:{source_name}:{page_number}"
        
        # Chunk the page text
        text_chunks = chunk_text(text, chunk_size, overlap)
        
        # Create DocumentChunk for each text chunk
        for chunk_index, chunk_text_content in enumerate(text_chunks):
            # Generate chunk ID from page_key + chunk_index
            base = f"{page_key}:{chunk_index}"
            chunk_id = "chunk_" + hashlib.sha1(base.encode("utf-8")).hexdigest()[:12]
            
            metadata = {
                "source_type": "pdf",
                "source_name": source_name,
                "page": page_number,
                "chunk_index": chunk_index,
                "game": game,
                "page_key": page_key,  # Include for debugging
            }
            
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


