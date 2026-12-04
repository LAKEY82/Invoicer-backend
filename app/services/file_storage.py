"""
Stores original invoice files in Supabase Storage.

Files are kept at:  <user_id>/<invoice_id>/<safe filename>
in a private bucket, and are only reachable through short-lived
signed URLs created for the file's owner.
"""

import re

from app.core.config import SUPABASE_BUCKET
from app.database.supabase_client import get_supabase


SIGNED_URL_SECONDS = 60 * 60  # 1 hour

# Detected file type (from document_reader) -> Content-Type to store with.
# Types a browser could run code from (SVG, HTML...) are stored as
# downloads instead of being displayed.
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "jpeg": "image/jpeg",
    "mpo": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "gif": "image/gif",
    "bmp": "image/bmp",
    "tiff": "image/tiff",
    "heif": "image/heic",
    "ico": "image/x-icon",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "epub": "application/epub+zip",
    "xps": "application/vnd.ms-xpsdocument",
    "text": "text/plain; charset=utf-8",
}

DEFAULT_CONTENT_TYPE = "application/octet-stream"


def content_type_for(file_type: str) -> str:
    return CONTENT_TYPES.get(file_type.lower(), DEFAULT_CONTENT_TYPE)


def _safe_filename(filename: str) -> str:
    """Storage keys only allow a limited set of characters."""
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", filename).strip("._")
    return (name or "file")[:120]


def _bucket():
    return get_supabase().storage.from_(SUPABASE_BUCKET)


def upload_invoice_file(
    user_id: str,
    invoice_id: str,
    filename: str,
    file_bytes: bytes,
    content_type: str,
) -> str:
    """Upload the original file and return its storage path."""

    path = f"{user_id}/{invoice_id}/{_safe_filename(filename)}"

    _bucket().upload(
        path,
        file_bytes,
        {"content-type": content_type, "upsert": "false"},
    )

    return path


def delete_invoice_file(path: str) -> None:
    _bucket().remove([path])


def create_file_url(path: str, download_name: str | None = None) -> str:
    """Temporary link to the file (expires after SIGNED_URL_SECONDS)."""

    options = {"download": download_name} if download_name else None

    result = _bucket().create_signed_url(path, SIGNED_URL_SECONDS, options)

    url = result.get("signedURL") or result.get("signedUrl")

    if not url:
        raise RuntimeError("Supabase did not return a signed URL.")

    return url
