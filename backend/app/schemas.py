"""Pydantic schemas for FastAPI request/response models and Instructor structured outputs.

This module defines the data structures used for the Unmatched MVP runtime backend,
including request validation and structured response formats.
"""

from pydantic import BaseModel, Field


class Citation(BaseModel):
    """Citation reference to a source document chunk."""

    source: str = Field(..., description="PDF filename of the source document")
    page: int = Field(..., description="Page number in the source document")
    chunk_id: str | None = Field(None, description="Optional identifier for the specific chunk")
    game: str | None = Field(None, description="Optional game identifier (e.g., 'unmatched')")


class AskRequest(BaseModel):
    """Request schema for asking a question to the RAG system."""

    question: str = Field(..., description="The user's question to be answered")
    game: str | None = Field(None, description="Game identifier (defaults to 'unmatched' if None)")
    top_k: int = Field(6, description="Number of top chunks to retrieve for context")


class AskResponse(BaseModel):
    """Response schema for structured output from Instructor (RAG answer with citations)."""

    answer: str = Field(..., description="The generated answer to the user's question")
    citations: list[Citation] = Field(..., description="List of citations supporting the answer")
    needs_clarification: bool = Field(..., description="Whether the question needs clarification")
    clarification_question: str | None = Field(
        None, description="Optional follow-up question if clarification is needed"
    )
    confidence: float | None = Field(
        None, ge=0.0, le=1.0, description="Confidence score between 0 and 1 (optional)"
    )

