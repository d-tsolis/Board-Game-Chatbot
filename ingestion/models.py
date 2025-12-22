"""Models for the ingestion pipeline."""

import hashlib
from typing import Any

from pydantic import BaseModel, Field


class DocumentChunk(BaseModel):
    """Represents a chunk of a document for vector storage."""

    id: str = Field(..., description="Unique identifier for the chunk")
    text: str = Field(..., description="The text content of the chunk")
    metadata: dict[str, Any] = Field(
        ...,
        description="Metadata about the chunk, including source information",
    )

    def __init__(self, **data: Any) -> None:
        """Initialize DocumentChunk with validation of required metadata fields."""
        super().__init__(**data)
        # Validate required metadata fields
        required_fields = {"source_type", "source_name"}
        if not required_fields.issubset(self.metadata.keys()):
            missing = required_fields - set(self.metadata.keys())
            raise ValueError(f"Missing required metadata fields: {missing}")


def make_chunk_id(source_name: str, page: int | None, chunk_index: int) -> str:
    """
    Generate a stable, deterministic ID for a document chunk.

    Args:
        source_name: Name of the source document (e.g., PDF filename)
        page: Page number (if applicable), or None
        page: Chunk index within the document/page

    Returns:
        A stable chunk ID prefixed with 'chunk_' followed by a short hash.
    """
    # Create a deterministic string representation
    page_str = str(page) if page is not None else "None"
    key = f"{source_name}|{page_str}|{chunk_index}"

    # Generate SHA1 hash and take first 12 characters for readability
    hash_obj = hashlib.sha1(key.encode("utf-8"))
    hash_hex = hash_obj.hexdigest()[:12]

    return f"chunk_{hash_hex}"
