"""Controller for /ask endpoint."""

from fastapi import HTTPException

from backend.app.schemas import AskRequest, AskResponse
from backend.app.services.ask_service import AskService


def handle_ask(request: AskRequest, ask_service: AskService, request_id: str) -> AskResponse:
    """
    Handle /ask endpoint request.
    
    Args:
        request: AskRequest containing question, optional game, and top_k
        ask_service: AskService instance for orchestration
        request_id: Unique request identifier for observability
        
    Returns:
        AskResponse with answer, citations, and metadata
        
    Raises:
        HTTPException: If an error occurs during processing
    """
    try:
        return ask_service.handle_ask(request, request_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

