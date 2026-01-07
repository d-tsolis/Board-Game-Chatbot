"""Configuration and paths for the ingestion pipeline (MVP)."""

from pathlib import Path

# Import database URL from backend settings to avoid duplication
from backend.app.settings import DATABASE_URL

# Resolve PROJECT_ROOT relative to this file (ingestion/settings.py)
# This file is at ingestion/settings.py, so PROJECT_ROOT is parent directory
_PROJECT_ROOT = Path(__file__).parent.parent.resolve()

# Data directory paths
DATA_DIR = _PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"

# Embedding model configuration (local sentence-transformers)
EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


# Chunking configuration (character-based, MVP)
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200

