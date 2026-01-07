"""FastAPI main application for Board Game Rules Assistant MVP runtime backend.

Run with:
    uvicorn backend.app.main:app --reload
"""

import logging
import uuid

from fastapi import FastAPI, Response

from backend.app.schemas import AskRequest, AskResponse
from backend.app.controllers.ask_controller import handle_ask
from backend.app.providers.embedding_provider import EmbeddingProvider
from backend.app.services.retrieval_engine import RetrievalEngine
from backend.app.services.ask_service import AskService
from backend.app.logging_config import setup_logging

app = FastAPI(title="Board Game Rules Assistant", version="0.1.0")


@app.on_event("startup")
async def startup_event():
    """Initialize logging on application startup."""
    setup_logging()
    logger = logging.getLogger(__name__)
    logger.info("Logging initialized")

# Initialize services (dependency injection)
_embedding_provider = EmbeddingProvider()

# Use Postgres vector store
from backend.app.storage.postgres_vector_store import PostgresVectorStore
_vector_store = PostgresVectorStore()
_retrieval_engine = RetrievalEngine(
    embedding_provider=_embedding_provider,
    vector_store=_vector_store
)
_ask_service = AskService(retrieval_engine=_retrieval_engine)


@app.get("/health")
def health_check():
    """Health check endpoint (no models loaded)."""
    return {"status": "ok"}


@app.post("/ask")
def ask_question(request: AskRequest, response: Response) -> AskResponse:
    """
    Answer a question using RAG retrieval and LLM generation.
    
    Args:
        request: AskRequest containing question, optional game, and top_k
        response: FastAPI Response object for setting headers
        
    Returns:
        AskResponse with answer, citations, and metadata
    """
    request_id = str(uuid.uuid4())
    response.headers["X-Request-Id"] = request_id
    return handle_ask(request, _ask_service, request_id)
