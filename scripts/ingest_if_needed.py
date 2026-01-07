"""Script to conditionally run ingestion only if Postgres chunks table is empty.

This script checks if the chunks table has any data. If it does and --reset is not passed,
it skips ingestion. Otherwise, it runs the ingestion command with the provided flags.
"""

import logging
import os
import subprocess
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# Try to load .env file if python-dotenv is available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import psycopg

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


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


def has_chunks() -> bool:
    """Check if chunks table has any data.
    
    Returns:
        True if at least one chunk exists, False otherwise
    """
    database_url = _get_database_url()
    try:
        with psycopg.connect(database_url) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM chunks LIMIT 1")
                row = cur.fetchone()
                return row is not None
    except Exception as e:
        logger.error(f"Failed to check chunks table: {e}")
        # If we can't check, assume empty and proceed with ingestion
        return False


def main():
    """Main entry point."""
    # Check if --reset flag is present
    has_reset_flag = "--reset" in sys.argv
    
    # If --reset is passed, always run ingestion
    if has_reset_flag:
        logger.info("--reset flag detected, running ingestion...")
    else:
        # Check if chunks exist
        if has_chunks():
            logger.info("DB already populated, skipping ingestion")
            sys.exit(0)
        else:
            logger.info("DB is empty, running ingestion...")
    
    # Run the ingestion command with all provided arguments
    # Use the same command as docker-compose.yml: python -m ingestion.ingest --with-umdb
    # But pass through all arguments from sys.argv (excluding script name)
    cmd = ["python", "-m", "ingestion.ingest"] + sys.argv[1:]
    
    logger.info(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd)
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()

