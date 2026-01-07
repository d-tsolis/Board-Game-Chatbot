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


def answer_question(
    question: str, 
    system_prompt: str, 
    citations: list[Citation],
) -> AskResponse:
    """Generate a structured answer to a question using OpenAI with Instructor.
    
    Args:
        question: The user's question to be answered
        system_prompt: The rendered system prompt (already formatted via Jinja2)
        citations: List of citations corresponding to the context
        
    Returns:
        AskResponse: Structured response with answer, citations, and metadata
    """
    # Create a mapping from (source, page, chunk_id) to game field from original citations
    citation_game_map = {
        (cite.source, cite.page, cite.chunk_id): cite.game if cite.game is not None else DEFAULT_GAME
        for cite in citations
        if cite.chunk_id
    }
    
    # Call OpenAI with Instructor for structured output
    # Instructor returns the parsed AskResponse directly, but we need to capture usage info
    # Use mode='tools' or check if raw response is accessible
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        response_model=AskResponse,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": question},
        ],
    )
    
    # Extract model name and token usage if available
    # Instructor may expose raw response via _raw_response or similar attribute
    model_name = OPENAI_MODEL
    token_usage = None
    
    # Try to access raw OpenAI response for usage information
    # Instructor might store it in different ways
    raw_response_obj = None
    if hasattr(response, '_raw_response'):
        raw_response_obj = response._raw_response
    elif hasattr(response, '_response'):
        raw_response_obj = response._response
    elif hasattr(response, '__dict__') and '_raw_response' in response.__dict__:
        raw_response_obj = response.__dict__['_raw_response']
    
    # Extract usage information if raw response is available
    if raw_response_obj is not None:
        if hasattr(raw_response_obj, 'usage') and raw_response_obj.usage is not None:
            usage = raw_response_obj.usage
            token_usage = {}
            if hasattr(usage, 'prompt_tokens') and usage.prompt_tokens is not None:
                token_usage["prompt_tokens"] = usage.prompt_tokens
            if hasattr(usage, 'completion_tokens') and usage.completion_tokens is not None:
                token_usage["completion_tokens"] = usage.completion_tokens
            if hasattr(usage, 'total_tokens') and usage.total_tokens is not None:
                token_usage["total_tokens"] = usage.total_tokens
        
        # Try to get model from raw response if available
        if hasattr(raw_response_obj, 'model') and raw_response_obj.model:
            model_name = raw_response_obj.model
    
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

