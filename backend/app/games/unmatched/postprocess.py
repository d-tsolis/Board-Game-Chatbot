"""Unmatched-specific post-processing for responses."""

import re
from typing import List

from backend.app.schemas import AskResponse, Citation
from backend.app.storage.vector_store import RetrievedChunk
from backend.app.games.base.types import RoutingDecision


def build_chunk_id_to_text_mapping(chunks: List[RetrievedChunk]) -> dict[str, str]:
    """
    Build mapping from chunk_id -> doc_text from RetrievedChunk objects.
    
    Args:
        chunks: List of RetrievedChunk objects
        
    Returns:
        Dictionary mapping chunk_id to text content
    """
    return {chunk.chunk_id: chunk.text for chunk in chunks}


def compute_total_discard_effects(chunk_map: dict[str, str], cited_chunk_ids: list[str]) -> int | None:
    """
    Compute total discard effects across cited chunks.
    
    For each cited chunk:
    - Parse "Quantity in deck: (\d+)" (default to 1 if missing)
    - Parse "discards (\d+) card" (case-insensitive, default to 0 if missing)
    - Sum quantity * discard_amount
    
    Returns:
        Total discard effects, or None if parsing fails for all cited chunks (i.e., none found in chunk_map)
    """
    total = 0
    found_any_chunk = False
    
    for chunk_id in cited_chunk_ids:
        if chunk_id not in chunk_map:
            continue
        
        found_any_chunk = True
        doc_text = chunk_map[chunk_id]
        
        # Parse quantity in deck (default to 1)
        quantity_match = re.search(r"Quantity in deck:\s*(\d+)", doc_text, re.IGNORECASE)
        quantity = int(quantity_match.group(1)) if quantity_match else 1
        
        # Parse discard amount (default to 0)
        discard_match = re.search(r"discards\s+(\d+)\s+card", doc_text, re.IGNORECASE)
        discard_amount = int(discard_match.group(1)) if discard_match else 0
        
        total += quantity * discard_amount
    
    return total if found_any_chunk else None


def unmatched_apply_totals_postprocess(
    question: str,
    response: AskResponse,
    chunks: List[RetrievedChunk],
    citations: List[Citation],
    routing: RoutingDecision,
    detect_totals_intent_func,
    is_idont_know_response_func,
) -> AskResponse:
    """
    Apply Unmatched-specific totals post-processing to response.
    
    If the question has totals intent and the response is valid with citations,
    computes total discard effects across cited chunks and appends to answer.
    
    Args:
        question: The user's question
        response: The AskResponse to post-process
        chunks: List of RetrievedChunk objects used for context
        citations: List of Citation objects from retrieval
        routing: RoutingDecision from adapter.route()
        detect_totals_intent_func: Function to detect totals intent (from core)
        is_idont_know_response_func: Function to check if response is "I don't know" (from core)
        
    Returns:
        Updated AskResponse with totals appended if applicable, otherwise unchanged
    """
    # Check if totals post-processing should be applied
    if (
        detect_totals_intent_func(question) and
        not is_idont_know_response_func(response.answer) and
        response.citations
    ):
        chunk_map = build_chunk_id_to_text_mapping(chunks)
        cited_chunk_ids = [
            c.chunk_id.strip()
            for c in response.citations
            if c.chunk_id and c.chunk_id.strip()
        ]
        
        total = compute_total_discard_effects(chunk_map, cited_chunk_ids)
        if total is not None:
            response.answer += f"\nTotal discard effects across the deck (counting all copies): {total}."
    
    return response

