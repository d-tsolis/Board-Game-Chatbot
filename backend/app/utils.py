"""Shared utility functions for the backend application."""

from backend.app.settings import DEFAULT_GAME


def normalize_game_id(game: str | None) -> str:
    """
    Normalize game identifier to a standard format.
    
    Normalizes game IDs by:
    - Handling None → DEFAULT_GAME
    - Stripping whitespace
    - Converting to lowercase
    
    Args:
        game: Game identifier string (may have whitespace, mixed case, or be None)
        
    Returns:
        Normalized game identifier (lowercase, trimmed)
    """
    if game is None:
        return DEFAULT_GAME
    
    # Strip whitespace and lowercase
    normalized = game.strip().lower()
    
    # Handle empty string after stripping
    if not normalized:
        return DEFAULT_GAME
    
    return normalized

