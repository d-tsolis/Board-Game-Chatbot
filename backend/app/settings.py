"""Configuration module for FastAPI runtime backend.

Loads environment variables and exposes settings constants.
Note: .env file is not committed to git and must include OPENAI_API_KEY=...
"""

import os
from pathlib import Path

# Try to load .env file if python-dotenv is available
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    # Gracefully fall back if python-dotenv is not installed
    pass

# Resolve PROJECT_ROOT relative to this file (backend/app/settings.py)
# This file is at backend/app/settings.py, so PROJECT_ROOT is parent's parent directory
_PROJECT_ROOT = Path(__file__).parent.parent.parent.resolve()

# Required: OpenAI API Key
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError(
        "OPENAI_API_KEY environment variable is required. "
        "Please set it in your .env file (OPENAI_API_KEY=...) or environment."
    )

# Optional settings with defaults
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
DEFAULT_GAME = os.getenv("DEFAULT_GAME", "unmatched")
DEFAULT_TOP_K = int(os.getenv("DEFAULT_TOP_K", "6"))

# Database configuration
# Prefer DATABASE_URL if set, otherwise construct from POSTGRES_* environment variables
def _get_database_url() -> str:
    """Resolve database URL from environment variables.
    
    Priority:
    1. DATABASE_URL if set
    2. Construct from POSTGRES_* variables
    """
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return database_url
    
    # Construct from individual POSTGRES_* variables
    postgres_user = os.getenv("POSTGRES_USER", "postgres")
    postgres_password = os.getenv("POSTGRES_PASSWORD", "postgres")
    postgres_host = os.getenv("POSTGRES_HOST", "db")
    postgres_port = os.getenv("POSTGRES_PORT", "5432")
    postgres_db = os.getenv("POSTGRES_DB", "boardgame_db")
    
    return f"postgresql://{postgres_user}:{postgres_password}@{postgres_host}:{postgres_port}/{postgres_db}"

DATABASE_URL = _get_database_url()

