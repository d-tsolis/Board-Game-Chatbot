"""AskService orchestrates the RAG question-answering workflow."""

import re
import logging
import uuid
from typing import List

from backend.app.schemas import AskRequest, AskResponse, Citation
from backend.app.services.retrieval_engine import RetrievalEngine
from backend.app.games.registry import get_adapter
from backend.app.llm import answer_question
from backend.app.prompts.renderer import render_system_prompt
from backend.app.storage.vector_store import RetrievedChunk
from backend.app.settings import DEFAULT_GAME
from backend.app.utils import normalize_game_id

logger = logging.getLogger(__name__)



def normalize_idont_know_string(text: str) -> str:
    """
    Normalize "I don't know from the provided sources" detection.
    Handles smart apostrophes and minor punctuation differences.
    """
    if text is None:
        return ""

    # Normalize apostrophes: smart quotes and backticks -> straight apostrophe
    normalized = (
        text.replace("’", "'")
            .replace("‘", "'")
            .replace("`", "'")
    )

    # Lowercase + trim
    normalized = normalized.lower().strip()

    # Collapse internal whitespace
    normalized = re.sub(r"\s+", " ", normalized)

    # Strip common trailing punctuation (., !, ?, :)
    normalized = normalized.rstrip(".!?:").strip()

    return normalized


def is_idont_know_response(answer: str) -> bool:
    """Check if answer is equivalent to 'I don't know from the provided sources'."""
    normalized = normalize_idont_know_string(answer)
    # Accept both "don't" and "dont" (in case apostrophe was removed)
    valid_variants = {
        "i don't know from the provided sources",
        "i dont know from the provided sources"
    }
    return normalized in valid_variants


def detect_totals_intent(question: str) -> bool:
    """Detect if question is asking for totals across deck (case-insensitive)."""
    question_lower = question.lower()
    totals_keywords = [
        "in total",
        "total across",
        "across her deck",
        "across his deck",
        "across their deck",
        "in the deck in total"
    ]
    return any(keyword in question_lower for keyword in totals_keywords)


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


class AskService:
    """Service for handling ask requests with RAG orchestration."""
    
    def __init__(self, retrieval_engine: RetrievalEngine):
        self.retrieval_engine = retrieval_engine
    
    def handle_ask(self, request: AskRequest) -> AskResponse:
        """
        Handle an ask request with full orchestration.
        
        Args:
            request: AskRequest containing question, optional game, and top_k
            
        Returns:
            AskResponse with answer, citations, and metadata
        """
        # Generate request ID for logging
        request_id = str(uuid.uuid4())[:8]
        
        # Normalize game identifier end-to-end
        normalized_game = normalize_game_id(request.game)
        
        # Sanity log at /ask entry
        question_preview = request.question[:100] if len(request.question) > 100 else request.question
        logger.info(f"[{request_id}] /ask entry: question_preview={question_preview!r}, normalized_game={normalized_game!r}")
        
        # Get game adapter and route the question
        adapter = get_adapter(normalized_game)
        routing = adapter.route(request.question)
        
        # Heuristic: increase top_k for enumeration/completeness questions
        top_k = max(request.top_k, 40) if routing.is_enumeration else request.top_k
        
        # Build retrieval plan using adapter
        plan = adapter.build_retrieval_plan(
            question=request.question,
            top_k=top_k,
            routing=routing,
            game=normalized_game,
        )
        
        # Execute retrieval plan
        chunks, citations = self.retrieval_engine.execute(
            plan=plan,
            question=request.question,
        )
        
        # Build allowed_chunk_ids using stripped ids for normalization
        allowed_chunk_ids = {
            c.chunk_id.strip() 
            for c in citations 
            if c.chunk_id and c.chunk_id.strip()
        }
        
        # Log after retrieve() and before pre-LLM gate
        chunks_count = len(chunks)
        citations_count = len(citations)
        allowed_chunk_ids_count = len(allowed_chunk_ids)
        logger.info(f"[ASK] request_id={request_id}, normalized_game={normalized_game!r}, routing={routing}, chunks_count={chunks_count}, citations_count={citations_count}, allowed_chunk_ids_count={allowed_chunk_ids_count}")
        
        # Rule A: Deterministic validation gate - check for citeable chunks
        
        # If no citeable chunks or empty chunks, skip LLM entirely
        if not allowed_chunk_ids or not chunks:
            logger.info(f"[{request_id}] Pre-LLM gate triggered: empty context or no citeable chunks")
            return AskResponse(
                answer="I don't know from the provided sources.",
                citations=[],
                needs_clarification=True,
                clarification_question="Could you provide the exact card name, hero, or board situation you're asking about? Alternatively, please provide the relevant rulebook or card reference.",
                confidence=0.0
            )
        
        # Render system prompt using Jinja2 templates
        system_prompt = render_system_prompt(game=normalized_game, chunks=chunks, citations=citations)
        
        # Generate answer using LLM
        response = answer_question(
            question=request.question,
            system_prompt=system_prompt,
            citations=citations
        )
        
        # Map response citations back to full Citation objects from retrieve()
        # Create a mapping from chunk_id (normalized) to full Citation object
        citations_by_chunk_id = {
            c.chunk_id.strip(): c 
            for c in citations 
            if c.chunk_id and c.chunk_id.strip()
        }
        
        # Replace LLM-generated citations with full Citation objects from retrieve()
        full_citations = []
        for citation in response.citations:
            if citation.chunk_id:
                normalized_chunk_id = citation.chunk_id.strip()
                if normalized_chunk_id in citations_by_chunk_id:
                    full_citations.append(citations_by_chunk_id[normalized_chunk_id])
                else:
                    # Fallback: use the citation as-is if not found (shouldn't happen normally)
                    full_citations.append(citation)
            else:
                # Keep citations without chunk_id (shouldn't happen normally, but preserve behavior)
                full_citations.append(citation)
        
        response.citations = full_citations
        
        citations_count = len(response.citations)
        logger.info(f"[{request_id}] LLM response: citations_count={citations_count}")
        
        # Post-LLM validation via game adapter
        override = adapter.post_llm_validate(
            request=request,
            response=response,
            chunks=chunks,
            citations=citations,
            routing=routing,
        )
        if override:
            logger.info(f"[{request_id}] Post-LLM validation override triggered")
            return override
        
        # Rule B: Validate response strictly after LLM call
        # Check if answer is not "I don't know" (using robust detection) and not empty
        answer_is_valid = (
            response.answer.strip() != "" and 
            not is_idont_know_response(response.answer)
        )
        
        validation_failed = False
        
        # Validate citation integrity for ANY returned citations, even when needs_clarification=True
        if response.citations:
            # Every citation must have a non-empty chunk_id
            for citation in response.citations:
                if not citation.chunk_id or not citation.chunk_id.strip():
                    validation_failed = True
                    break
                # Normalize chunk_id by stripping whitespace before membership check
                normalized_chunk_id = citation.chunk_id.strip()
                # Every citation.chunk_id must be in allowed_chunk_ids
                if normalized_chunk_id not in allowed_chunk_ids:
                    validation_failed = True
                    break
        
        # If answer is valid (not "I don't know" and not empty), citations must be non-empty
        if answer_is_valid and not response.citations:
            validation_failed = True
        
        # Rule C: If validation fails, override response deterministically
        if validation_failed:
            logger.info(f"[{request_id}] Post-LLM validation gate triggered: citation integrity check failed")
            response = AskResponse(
                answer="I don't know from the provided sources.",
                citations=[],
                needs_clarification=True,
                clarification_question="Could you restate your question with the specific card name, hero, or step you're asking about?",
                confidence=0.0
            )
        
        # Strict post-validation gate (after citation validation)
        # 1) If the response is the canonical "I don't know from the provided sources.", normalize and return
        if is_idont_know_response(response.answer):
            response = AskResponse(
                answer=response.answer,
                citations=[],
                needs_clarification=True,
                clarification_question=None,
                confidence=0.0
            )
            logger.info(f"[{request_id}] Post-LLM gate triggered: I don't know response detected")
            return response
        
        # 2) Deduplicate response.citations by chunk_id (preserve first-seen order)
        seen_chunk_ids = set()
        deduplicated_citations = []
        for citation in response.citations:
            chunk_id_key = citation.chunk_id.strip() if citation.chunk_id else None
            if chunk_id_key and chunk_id_key not in seen_chunk_ids:
                seen_chunk_ids.add(chunk_id_key)
                deduplicated_citations.append(citation)
            elif not chunk_id_key:
                # Keep citations without chunk_id (shouldn't happen normally, but preserve behavior)
                deduplicated_citations.append(citation)
        response.citations = deduplicated_citations
        
        # 3) Strict ban: if answer contains "included for clarity", override to I-don't-know
        if "included for clarity" in response.answer.lower():
            logger.info(f"[{request_id}] Post-LLM gate triggered: 'included for clarity' detected")
            response = AskResponse(
                answer="I don't know from the provided sources.",
                citations=[],
                needs_clarification=True,
                clarification_question=None,
                confidence=0.0
            )
            return response
        
        # 4) Enumeration evidence gate
        # Count enumerated items in response.answer by counting lines that start with "- " or "<digit>."
        enumerated_count = 0
        for line in response.answer.split('\n'):
            stripped_line = line.strip()
            if stripped_line.startswith('- ') or (
                stripped_line and stripped_line[0].isdigit() and
                len(stripped_line) > 1 and stripped_line[1] == '.'
            ):
                enumerated_count += 1
        
        # Only treat it as enumeration if enumerated_count >= 2
        if enumerated_count >= 2:
            # Count unique cited chunk_ids
            unique_cited_chunk_ids = len({
                c.chunk_id.strip()
                for c in response.citations
                if c.chunk_id and c.chunk_id.strip()
            })
            
            # If enumerated_count >= 2 and unique_cited_chunk_ids < enumerated_count, override
            if unique_cited_chunk_ids < enumerated_count:
                logger.info(f"[{request_id}] Post-LLM gate triggered: enumeration evidence gate failed (enumerated={enumerated_count}, cited={unique_cited_chunk_ids})")
                response = AskResponse(
                    answer="I don't know from the provided sources.",
                    citations=[],
                    needs_clarification=True,
                    clarification_question=None,
                    confidence=0.0
                )
        
        # 5) Total across deck post-processor
        if (
            detect_totals_intent(request.question) and
            not is_idont_know_response(response.answer) and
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
        
        logger.info(f"[{request_id}] Request completed successfully")
        return response

