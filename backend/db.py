import logging
import os
from functools import lru_cache

from fastapi import HTTPException
from supabase import Client, create_client

logger = logging.getLogger(__name__)


# One client for the process: building one per call cost a fresh HTTP client
# and connection on every query. A missing env var raises and is not cached.
@lru_cache(maxsize=1)
def get_supabase() -> Client:
    url = os.environ.get("SUPABASE_URL", "").strip()
    key = os.environ.get("SUPABASE_KEY", "").strip()
    if not url or not key:
        raise RuntimeError(
            "SUPABASE_URL and SUPABASE_KEY environment variables must be set"
        )
    return create_client(url, key)


def database_error(e: Exception) -> HTTPException:
    """The 500 to raise when a query fails. The cause goes to the log only,
    because it can name tables, columns, and the database host."""
    logger.error("database error: %s: %s", type(e).__name__, e)
    return HTTPException(status_code=500, detail="Could not reach our records. Please try again.")
