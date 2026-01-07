"""Jinja2-based prompt renderer."""

import hashlib
from dataclasses import dataclass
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


@dataclass
class RenderedPrompt:
    """Container for rendered prompt with metadata."""
    
    prompt: str
    template_name: str
    template_path: str
    prompt_hash: str
    
    def __str__(self) -> str:
        """Allow using RenderedPrompt as a string for backward compatibility."""
        return self.prompt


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


def render_system_prompt(
    game: str, 
    chunks: List[RetrievedChunk], 
    citations: list[Citation],
    include_hash: bool = False
) -> str | RenderedPrompt:
    """
    Render the full system prompt template with chunks and citations.
    
    Args:
        game: Game identifier (e.g., "unmatched")
        chunks: List of RetrievedChunk objects
        citations: List of Citation objects
        include_hash: If True, return RenderedPrompt with metadata; if False, return string (default: False)
        
    Returns:
        If include_hash=False: Rendered system prompt string (backward compatible)
        If include_hash=True: RenderedPrompt object with prompt, template_name, template_path, prompt_hash
    """
    # Defensively normalize game (should already be normalized, but ensure consistency)
    normalized_game = normalize_game_id(game)
    
    # Get adapter and determine template path
    adapter = get_adapter(normalized_game)
    template_path = adapter.get_prompt_template(normalized_game)
    
    # Extract template name (filename without extension)
    template_name = Path(template_path).stem
    
    template = _env.get_template(template_path)
    rendered = template.render(chunks=chunks, citations=citations)
    
    # Return string for backward compatibility
    if not include_hash:
        return rendered
    
    # Calculate prompt hash
    prompt_hash = hashlib.sha256(rendered.encode('utf-8')).hexdigest()
    
    return RenderedPrompt(
        prompt=rendered,
        template_name=template_name,
        template_path=template_path,
        prompt_hash=prompt_hash
    )

