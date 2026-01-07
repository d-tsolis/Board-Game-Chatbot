"""Pytest configuration for test suite.

Loads .env file (if available) before tests run to make environment variables
like DATABASE_URL available to tests without manual export.

For local pytest runs, constructs DATABASE_URL from POSTGRES_* variables
if DATABASE_URL is missing, using host=localhost instead of the container hostname.
"""

import os
from pathlib import Path

import pytest

# Try to load .env file if python-dotenv is available
try:
    from dotenv import load_dotenv
    
    # Resolve PROJECT_ROOT relative to this file (tests/conftest.py)
    # This file is at tests/conftest.py, so PROJECT_ROOT is parent directory
    _PROJECT_ROOT = Path(__file__).parent.parent.resolve()
    _ENV_FILE = _PROJECT_ROOT / ".env"
    
    # Load .env file if it exists (silently skip if not found)
    if _ENV_FILE.exists():
        load_dotenv(_ENV_FILE)
except ImportError:
    # Gracefully fall back if python-dotenv is not installed
    pass

# For local pytest: construct DATABASE_URL from POSTGRES_* if missing
# Use host=localhost for local pytest runs (containers use host=db)
if not os.getenv("DATABASE_URL"):
    postgres_user = os.getenv("POSTGRES_USER")
    postgres_password = os.getenv("POSTGRES_PASSWORD")
    postgres_db = os.getenv("POSTGRES_DB")
    postgres_port = os.getenv("POSTGRES_PORT", "5432")
    
    # Only construct if we have the essential POSTGRES_* variables
    if postgres_user and postgres_password and postgres_db:
        # Use localhost for local pytest runs (not the container hostname)
        database_url = f"postgresql://{postgres_user}:{postgres_password}@localhost:{postgres_port}/{postgres_db}"
        os.environ["DATABASE_URL"] = database_url

# Check if Postgres is reachable after resolving DATABASE_URL
_database_url = os.getenv("DATABASE_URL")
_DATABASE_AVAILABLE = None

if _database_url:
    try:
        import psycopg
        with psycopg.connect(_database_url, connect_timeout=2):
            pass
        _DATABASE_AVAILABLE = True
    except Exception:
        _DATABASE_AVAILABLE = False


def pytest_collection_modifyitems(config, items):
    """Skip DB-dependent tests if Postgres is not reachable."""
    if _database_url and not _DATABASE_AVAILABLE:
        # Skip tests that use DATABASE_URL or psycopg.connect
        skip_marker = pytest.mark.skip(
            reason="Postgres is not reachable (DATABASE_URL is set but connection failed). "
                   "Skipping DB-dependent test."
        )
        for item in items:
            # Check if test uses DATABASE_URL or psycopg.connect
            import inspect
            try:
                # Check test function source
                if hasattr(item, 'function') and item.function:
                    source = inspect.getsource(item.function)
                    if 'DATABASE_URL' in source or 'psycopg.connect' in source:
                        item.add_marker(skip_marker)
            except Exception:
                pass

