"""Registry for game adapters."""

from backend.app.games.base.adapter import BaseGameAdapter
from backend.app.games.unmatched.adapter import UnmatchedAdapter


def get_adapter(game_id: str) -> BaseGameAdapter:
    """
    Get the appropriate game adapter for the given game_id.
    
    Args:
        game_id: The game identifier (e.g., "unmatched")
        
    Returns:
        BaseGameAdapter instance for the game, or BaseGameAdapter if unknown
    """
    if game_id == "unmatched":
        return UnmatchedAdapter()
    
    # Return base adapter for unknown games
    return BaseGameAdapter()

