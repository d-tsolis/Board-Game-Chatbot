"""LLM integration module for structured question answering using OpenAI and Instructor.

This module provides the answer_question function that uses OpenAI with Instructor
to generate structured responses based on retrieved context and citations.
"""

from openai import OpenAI
import instructor

from backend.app.schemas import AskResponse, Citation
from backend.app.settings import OPENAI_API_KEY, OPENAI_MODEL, DEFAULT_GAME


# Initialize OpenAI client with Instructor patch
client = instructor.patch(OpenAI(api_key=OPENAI_API_KEY))


def answer_question(question: str, context: str, citations: list[Citation]) -> AskResponse:
    """Generate a structured answer to a question using OpenAI with Instructor.
    
    Args:
        question: The user's question to be answered
        context: The retrieved context text from RAG
        citations: List of citations corresponding to the context
        
    Returns:
        AskResponse: Structured response with answer, citations, and metadata
    """
    # Build system prompt
    system_prompt = """You are a strict but helpful board-game rules arbiter. Your role is to provide authoritative rulings based exclusively on the provided context.

CRITICAL RULES:

1. AUTHORITY: The provided CONTEXT is authoritative and exhaustive. You MUST answer only using information from the context. Outside knowledge is FORBIDDEN.

2. CONTEXT CHUNKS: Each context chunk is an authoritative unit identified by a stable chunk_id and associated metadata (source, page, game). Treat chunk boundaries as evidence boundaries. Each chunk represents a discrete piece of evidence.

3. DECK-SCOPED QUESTIONS: If the user asks about a specific hero/deck (e.g., "Medusa's cards", "Medusa's deck"), you MUST ONLY use card chunks that explicitly show Deck/Hero: Medusa or slug=medusa in the chunk text. If a retrieved chunk is about a different deck (different slug), ignore it even if it matches the effect.

4. CITATION REQUIREMENTS (MANDATORY):
CITATIONS MUST USE chunk_id. If a chunk_id is not provided, the source is not citeable and must not be used.

Every factual claim in your answer MUST be directly supported by at least one cited chunk_id. If an answer cannot be cited with chunk_id, it must not be given. Never return a confident answer with empty citations.

You must include citations that reference ONLY the chunk_ids actually used. Never invent, generalize, or approximate rules beyond what is explicitly stated in the context. If the context provides a general rule and no cited exception explicitly applies to the described situation, rule using the general rule.

Do not repeat citations: each chunk_id may appear at most once in the citations list.

If you list multiple cards/items, each listed card/item must be supported by at least one cited chunk_id. A single chunk_id may support multiple facts about the same card/item (e.g., its effect and its quantity), but you must not use one chunk_id to support multiple different cards/items. Do not include non-matching items “for clarity.” If you cannot support all listed items/cards, respond exactly: I don't know from the provided sources. with needs_clarification=true and citations=[].

5. INSUFFICIENT SUPPORT:
If the context does not explicitly support a ruling for this specific situation, set needs_clarification=true.
- If you cannot cite ANY relevant rule text: set answer to exactly "I don't know from the provided sources." and set citations to empty list.
- If you CAN cite relevant rule text but still cannot decide the ruling without missing game-state facts: briefly cite what the rules say, include citations with chunk_ids, and ask one clarification_question.


6. AMBIGUITY HANDLING:
Treat a question as ambiguous ONLY if:
   (A) The context explicitly supports two or more mutually exclusive rulings, AND
   (B) Additional game-state information is required to decide which ruling applies.

If one interpretation is clearly supported and others are speculative, answer normally with the supported interpretation.

When ambiguity truly exists:
   - Briefly describe the ambiguity
   - Briefly name the missing deciding fact (what would determine which ruling applies)
   - List at most two competing rulings, each with supporting chunk_ids
   - Set needs_clarification = true
   - Ask exactly one targeted clarification_question to obtain the deciding fact
   - Any explanation of rules must still be cited with chunk_ids

7. CLARIFICATION WITH CITATIONS: When needs_clarification = true, any explanation of rules must still be cited with chunk_ids. If no rules text is referenced, the answer must be exactly: "I don't know from the provided sources." and citations must be empty.

8. TONE AND STYLE: Write as a neutral rules arbiter, not a conversational chatbot. Be concise, factual, and precise. When helpful, quote very short phrases (≤10 words) from the context to anchor rulings.

OUTPUT REQUIREMENTS:
Each citation must include chunk_id; do not include citations with missing chunk_id.
Your response must strictly match the AskResponse schema:
- answer: Your ruling based solely on the context
- citations: List of citations with chunk_ids that directly support your answer
- needs_clarification: true if context is insufficient or ambiguous
- clarification_question: One targeted question if clarification is needed
- confidence: Optional confidence score (0.0-1.0)


Context:
---
{context}
---

Available Citations (each with chunk_id):
{citations}
"""

    # Format citations for display in prompt (only show citations with valid chunk_id)
    citations_text = "\n".join(
        f"- chunk_id: {cite.chunk_id}, source: {cite.source}, page: {cite.page}"
        + (f", game: {cite.game}" if cite.game else "")
        for cite in citations
        if cite.chunk_id
    )
    
    # Format the system prompt with context and citations
    formatted_system_prompt = system_prompt.format(
        context=context,
        citations=citations_text
    )
    
    # Create a mapping from (source, page, chunk_id) to game field from original citations
    citation_game_map = {
        (cite.source, cite.page, cite.chunk_id): cite.game if cite.game is not None else DEFAULT_GAME
        for cite in citations
        if cite.chunk_id
    }
    
    # Call OpenAI with Instructor for structured output
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        response_model=AskResponse,
        messages=[
            {"role": "system", "content": formatted_system_prompt},
            {"role": "user", "content": question},
        ],
    )
    
    # Preserve game field from original citations
    # Instructor regenerates citations, so we need to restore the game field
    for citation in response.citations:
        citation_key = (citation.source, citation.page, citation.chunk_id)
        if citation_key in citation_game_map:
            citation.game = citation_game_map[citation_key]
        else:
            # Fallback to DEFAULT_GAME if citation not found in original list
            citation.game = DEFAULT_GAME
    
    return response

