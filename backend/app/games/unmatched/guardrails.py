"""Unmatched-specific guardrail functions for deck-chunk validation."""

import logging
import re
from typing import List

from backend.app.schemas import AskResponse
from backend.app.storage.vector_store import RetrievedChunk
from backend.app.games.unmatched.routing import (
    detect_deck_slug,
    has_deck_intent,
    is_enumeration_question,
)

logger = logging.getLogger(__name__)


def chunk_matches_deck_slug(chunk_text: str, slug: str) -> bool:
    """
    Check if a chunk text contains a Deck/Hero header with the specified slug.
    
    More robust than strict regex: allows for formatting variations like:
    - "Deck/Hero: Name (slug=xxx)"
    - "Deck/Hero:Name (slug=xxx)" (no space)
    - Slug on same line or next line after Deck/Hero header
    
    Args:
        chunk_text: The text content of the chunk
        slug: The deck slug to match (e.g., "medusa", "black-widow")
        
    Returns:
        True if chunk contains Deck/Hero header with matching slug, False otherwise
    """
    if not chunk_text or not slug:
        return False
    
    # Escape the slug for regex
    escaped_slug = re.escape(slug)
    
    # Look for Deck/Hero header with optional spaces and formatting variations
    # Pattern allows for:
    # - "Deck/Hero:" or "Deck / Hero:" (with spaces)
    # - Slug in parentheses: (slug=xxx) on same line or within a few lines
    # - Multi-line matching to handle cases where slug appears near Deck/Hero header
    
    # First, find all Deck/Hero header positions
    deck_hero_pattern = r"Deck\s*/?\s*Hero\s*:"
    matches = list(re.finditer(deck_hero_pattern, chunk_text, re.IGNORECASE))
    
    if not matches:
        return False
    
    # For each Deck/Hero header, check if slug appears nearby (within 500 chars)
    for match in matches:
        start_pos = match.start()
        # Look ahead up to 500 characters for the slug pattern
        search_window = chunk_text[start_pos:start_pos + 500]
        
        # Look for slug=xxx pattern (with optional spaces around =)
        slug_pattern = rf"slug\s*=\s*{escaped_slug}"
        if re.search(slug_pattern, search_window, re.IGNORECASE):
            return True
    
    return False


def chunk_belongs_to_deck(chunk_text: str, deck_slug: str) -> bool:
    """
    Check if a chunk belongs to the specified deck.
    
    This is an alias for chunk_matches_deck_slug() to provide semantic clarity
    in enumeration query contexts.
    
    Args:
        chunk_text: The text content of the chunk
        deck_slug: The deck slug to match (e.g., "medusa", "black-widow")
        
    Returns:
        True if chunk belongs to the deck, False otherwise
    """
    return chunk_matches_deck_slug(chunk_text, deck_slug)


def unmatched_deck_scope_guardrail(
    request_question: str,
    normalized_game: str,
    response: AskResponse,
    chunks: List[RetrievedChunk],
) -> AskResponse | None:
    """
    Post-LLM Unmatched deck-scope guardrail.
    
    Verify that cited chunks match the requested deck slug for Unmatched questions.
    Only validates when deck_intent is True and only checks UMDB/deck-header chunks.
    
    Args:
        request_question: The original question from the request
        normalized_game: The normalized game identifier
        response: The AskResponse from the LLM
        chunks: List of RetrievedChunk objects used for context
        
    Returns:
        AskResponse if validation fails (to override), None otherwise
    """
    # Only apply to Unmatched game
    if normalized_game != "unmatched":
        return None
    
    # Detect deck slug and compute deck intent
    requested_deck_slug = detect_deck_slug(request_question)
    is_enumeration = is_enumeration_question(request_question)
    use_metadata_enumeration = (
        normalized_game == "unmatched" and requested_deck_slug and is_enumeration
    )
    deck_intent = has_deck_intent(
        request_question, use_metadata_enumeration=use_metadata_enumeration
    )
    
    # Only validate when we have deck intent, a deck slug, and citations
    if not (requested_deck_slug and deck_intent and response.citations):
        return None
    
    # Build chunk_id to text mapping
    chunk_map = {chunk.chunk_id: chunk.text for chunk in chunks}
    
    # Validate each citation
    for citation in response.citations:
        if not citation.chunk_id:
            continue
        
        chunk_id = citation.chunk_id.strip()
        if chunk_id not in chunk_map:
            continue
        
        chunk_text = chunk_map[chunk_id]
        # Skip validation for PDF chunks (those without "Deck/Hero" header and not UMDB)
        # Only enforce deck validation for UMDB-like chunks
        if "Deck/Hero" not in chunk_text and not citation.source.startswith("UMDB"):
            continue
        
        # Verify chunk belongs to requested deck using robust helper
        if not chunk_belongs_to_deck(chunk_text, requested_deck_slug):
            logger.info(
                f"Post-LLM Unmatched deck-scope guardrail triggered: "
                f"cited chunks don't match requested deck slug={requested_deck_slug}"
            )
            return AskResponse(
                answer="I don't know from the provided sources.",
                citations=[],
                needs_clarification=True,
                clarification_question="Which Unmatched hero/deck are you asking about (exact name/slug)?",
                confidence=0.0,
            )
    
    return None

