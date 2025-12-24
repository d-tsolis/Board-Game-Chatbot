"""Retrieval utilities for querying the persistent Chroma vector store.

This module provides retrieval functionality that reuses existing ingestion modules
for embeddings and vector store access. It does not contain FastAPI code.
"""

import re

from ingestion.embeddings import embed_query
from ingestion.vectorstore import get_collection

from backend.app.schemas import Citation
from backend.app.settings import CHROMA_DIR, DEFAULT_GAME, DEFAULT_TOP_K


def _detect_deck_slug(question: str) -> str | None:
    """
    Detect requested deck slug from the question for obvious cases.
    
    Examples: "Medusa's ..." -> "medusa", "Bigfoot" -> "bigfoot", "black widow" -> "black-widow"
    
    Returns:
        Normalized slug (lowercase, spaces replaced with hyphens) or None if not detected
    """
    question_lower = question.lower()
    
    # Look for patterns like "X's", "in X's deck", "across X's deck"
    patterns = [
        r"(\w+(?:\s+\w+)?)'s",  # "Medusa's", "Black Widow's"
        r"in\s+(\w+(?:\s+\w+)?)'s\s+deck",  # "in Medusa's deck"
        r"across\s+(\w+(?:\s+\w+)?)'s\s+deck",  # "across Medusa's deck"
    ]
    
    for pattern in patterns:
        match = re.search(pattern, question_lower)
        if match:
            name = match.group(1).strip()
            return name.replace(" ", "-")
    
    return None


def retrieve(
    question: str, game: str | None = None, top_k: int | None = None
) -> tuple[str, list[Citation]]:
    """
    Retrieve relevant chunks from Chroma vector store for a given question.

    Args:
        question: The user's question to retrieve context for
        game: Optional game identifier (defaults to DEFAULT_GAME)
        top_k: Optional number of top chunks to retrieve (defaults to DEFAULT_TOP_K)

    Returns:
        Tuple of (context_text, citations) where:
        - context_text: Concatenated text from retrieved chunks with metadata headers
        - citations: Deduplicated list of Citation objects (unique by chunk_id)
    """
    # Default parameters
    if game is None:
        game = DEFAULT_GAME
    if top_k is None:
        top_k = DEFAULT_TOP_K

    # Detect deck slug from question for priority-based routing
    requested_deck_slug = _detect_deck_slug(question)
    
    # Determine query size and routing strategy
    question_lower = question.lower()
    enumeration_words = ["which", "list", "all", "total", "how many"]
    is_enumeration = any(word in question_lower for word in enumeration_words)
    
    if requested_deck_slug:
        # Deck-scoped: query with max(top_k, 250)
        query_n_results = max(top_k, 250)
    elif is_enumeration:
        # Enumeration: query with max(top_k, 120)
        query_n_results = max(top_k, 120)
    else:
        # Default behavior
        query_n_results = top_k

    # Embed the question
    query_embedding = embed_query(question)

    # Get collection and query
    collection = get_collection()

    # Build query parameters
    query_params = {
        "query_embeddings": [query_embedding],
        "n_results": query_n_results,
    }

    # Query Chroma
    results = collection.query(**query_params)

    # Handle empty results
    if not results["ids"] or not results["ids"][0]:
        return "", []

    # Extract results
    ids = results["ids"][0]
    documents = results["documents"][0]
    metadatas = results["metadatas"][0]

    # Apply priority-based source ordering
    if requested_deck_slug:
        # Deck-scoped: prioritize deck-matching UMDB chunks, then up to 10 non-UMDB chunks
        deck_matching_ids = []
        deck_matching_documents = []
        deck_matching_metadatas = []
        non_umdb_ids = []
        non_umdb_documents = []
        non_umdb_metadatas = []
        
        for chunk_id, doc_text, metadata in zip(ids, documents, metadatas):
            source_type = metadata.get("source_type", "")
            source_name = metadata.get("source_name") or metadata.get("source") or ""
            
            # Check if this is a UMDB chunk
            is_umdb = (source_type == "umdb") or (str(source_name).startswith("UMDB "))
            
            if is_umdb:
                # Check if chunk contains slug=<requested_deck_slug> on a Deck/Hero: line
                pattern = rf"Deck/Hero:.*\(slug={re.escape(requested_deck_slug)}\)"
                if re.search(pattern, doc_text):
                    deck_matching_ids.append(chunk_id)
                    deck_matching_documents.append(doc_text)
                    deck_matching_metadatas.append(metadata)
            else:
                # Collect non-UMDB chunks (PDFs, etc.)
                non_umdb_ids.append(chunk_id)
                non_umdb_documents.append(doc_text)
                non_umdb_metadatas.append(metadata)
        
        # Build final ordered list: deck-matching UMDB chunks first, then up to 10 non-UMDB chunks
        if deck_matching_ids:
            ids = deck_matching_ids + non_umdb_ids[:10]
            documents = deck_matching_documents + non_umdb_documents[:10]
            metadatas = deck_matching_metadatas + non_umdb_metadatas[:10]
        else:
            # Fallback: if no deck-matching UMDB chunks, use unfiltered original results
            pass  # ids, documents, metadatas already contain original results
    
    elif is_enumeration:
        # Enumeration: prefer UMDB chunks first, then PDFs (up to 10)
        umdb_ids = []
        umdb_documents = []
        umdb_metadatas = []
        pdf_ids = []
        pdf_documents = []
        pdf_metadatas = []
        
        for chunk_id, doc_text, metadata in zip(ids, documents, metadatas):
            source_type = metadata.get("source_type", "")
            source_name = metadata.get("source_name") or metadata.get("source") or ""
            
            # Check if this is a UMDB chunk
            is_umdb = (source_type == "umdb") or (str(source_name).startswith("UMDB "))
            
            if is_umdb:
                umdb_ids.append(chunk_id)
                umdb_documents.append(doc_text)
                umdb_metadatas.append(metadata)
            else:
                # Assume non-UMDB are PDFs/rules
                pdf_ids.append(chunk_id)
                pdf_documents.append(doc_text)
                pdf_metadatas.append(metadata)
        
        # Build final ordered list: UMDB chunks first, then up to 10 PDFs
        ids = umdb_ids + pdf_ids[:10]
        documents = umdb_documents + pdf_documents[:10]
        metadatas = umdb_metadatas + pdf_metadatas[:10]

    # Build context text and collect citations
    context_parts = []
    citations_dict = {}  # Key: chunk_id -> Citation

    for chunk_id, doc_text, metadata in zip(ids, documents, metadatas):
        # Extract metadata defensively (handle both 'page' and 'page_number')
        source = metadata.get("source_name") or metadata.get("source") or "Unknown"
        page = metadata.get("page")
        if page is None:
            page = metadata.get("page_number")
        if page is None:
            page = 0  # Default if not found

        # Convert page to int if it's a string
        try:
            page = int(page)
        except (ValueError, TypeError):
            page = 0

        # Optionally filter by game if game metadata exists and matches
        metadata_game = metadata.get("game")
        if metadata_game and metadata_game != game:
            continue

        # Build context text with metadata header
        header = f"Source: {source}, Page: {page}, Chunk: {chunk_id}"
        context_parts.append(f"{header}\n{doc_text}")

        # Build citation key for deduplication (use chunk_id to ensure uniqueness per chunk)
        citation_key = chunk_id

        # Only add if not already present (deduplication)
        if citation_key not in citations_dict:
            citations_dict[citation_key] = Citation(
                source=source,
                page=page,
                chunk_id=chunk_id,
                game=game if game is not None else DEFAULT_GAME,
            )

    # Join context parts with double newline separator
    context_text = "\n\n".join(context_parts)

    # Convert citations dict to list
    citations = list(citations_dict.values())

    return context_text, citations

