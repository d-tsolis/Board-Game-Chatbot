"""Jinja2-based prompt renderer."""

from pathlib import Path
from jinja2 import Environment, FileSystemLoader
from typing import List

from backend.app.schemas import Citation
from backend.app.storage.vector_store import RetrievedChunk
from backend.app.utils import normalize_game_id
from backend.app.games.registry import get_adapter


# Get the templates directory
_TEMPLATES_DIR = Path(__file__).parent / "templates"

# Create Jinja2 environment
_env = Environment(
    loader=FileSystemLoader(str(_TEMPLATES_DIR)),
    trim_blocks=True,
    lstrip_blocks=True
)


def render_context_block(chunks: List[RetrievedChunk]) -> str:
    """
    Render the context block from retrieved chunks.
    
    Args:
        chunks: List of RetrievedChunk objects
        
    Returns:
        Rendered context block string
    """
    template = _env.get_template("context_block.j2")
    return template.render(chunks=chunks).rstrip()


def render_citations_block(citations: list[Citation]) -> str:
    """
    Render the citations block from Citation objects.
    
    Args:
        citations: List of Citation objects
        
    Returns:
        Rendered citations block string
    """
    template = _env.get_template("citations_block.j2")
    return template.render(citations=citations).rstrip()


def render_system_prompt(game: str, chunks: List[RetrievedChunk], citations: list[Citation]) -> str:
    """
    Render the full system prompt template with chunks and citations.
    
    Args:
        game: Game identifier (e.g., "unmatched")
        chunks: List of RetrievedChunk objects
        citations: List of Citation objects
        
    Returns:
        Rendered system prompt string
    """
    # Defensively normalize game (should already be normalized, but ensure consistency)
    normalized_game = normalize_game_id(game)
    
    # Get adapter and determine template path
    adapter = get_adapter(normalized_game)
    template_path = adapter.get_prompt_template(normalized_game)
    
    template = _env.get_template(template_path)
    return template.render(chunks=chunks, citations=citations)

