"""
Supabase is used ONLY for file storage (Supabase Storage): the original
uploaded invoice files. All invoice data and users live in MongoDB.
"""

import logging
from functools import lru_cache

from supabase import Client, create_client

from app.core.config import SUPABASE_BUCKET, SUPABASE_KEY, SUPABASE_URL


logger = logging.getLogger(__name__)

# Must match MAX_FILE_SIZE in app/api/routes.py
MAX_FILE_SIZE = 15 * 1024 * 1024


@lru_cache
def get_supabase() -> Client:
    """One shared Supabase client, created on first use."""
    return create_client(SUPABASE_URL, SUPABASE_KEY)


def ensure_bucket() -> None:
    """Create the private storage bucket if it doesn't exist yet."""

    storage = get_supabase().storage

    existing = {bucket.id for bucket in storage.list_buckets()}

    if SUPABASE_BUCKET in existing:
        return

    storage.create_bucket(
        SUPABASE_BUCKET,
        options={
            # Private: files are only reachable through signed URLs
            # that the API hands out to the file's owner.
            "public": False,
            "file_size_limit": MAX_FILE_SIZE,
        },
    )

    logger.info("Created Supabase storage bucket '%s'.", SUPABASE_BUCKET)


def ping() -> bool:
    """True if Supabase Storage is reachable and the bucket exists."""
    try:
        get_supabase().storage.get_bucket(SUPABASE_BUCKET)
        return True
    except Exception:
        return False
