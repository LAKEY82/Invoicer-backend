"""
Invoice data storage in MongoDB (collection: invoices).

Every invoice belongs to the user who created it, and every read /
delete is filtered by that user, so one user can never see or change
another user's invoices.

The original uploaded file is stored in Supabase Storage; the document
here only keeps its storage path (`file_path`).
"""

from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import DESCENDING

from app.database.mongodb import get_invoices_collection
from app.schemas.invoice import ExtractedInvoice


def _to_object_id(value) -> ObjectId | None:
    if isinstance(value, ObjectId):
        return value

    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        return None


def _to_api(document: dict) -> dict:
    """Convert a MongoDB document into a JSON-friendly dict."""
    document["id"] = str(document.pop("_id"))
    document["user_id"] = str(document["user_id"])
    document["has_file"] = bool(document.get("file_path"))
    return document


def new_invoice_id() -> ObjectId:
    """Ids are created up front so the file can be stored under them."""
    return ObjectId()


def save_invoice(
    invoice_id: ObjectId,
    user_id: ObjectId,
    filename: str,
    file_type: str,
    file_size: int,
    file_sha256: str,
    content_type: str,
    file_path: str | None,
    invoice_data: ExtractedInvoice
) -> str:
    """Insert an extracted invoice for a user and return its id."""

    get_invoices_collection().insert_one(
        {
            "_id": invoice_id,
            "user_id": user_id,
            "filename": filename,
            "file_type": file_type,
            "file_size": file_size,
            "file_sha256": file_sha256,
            "content_type": content_type,
            "file_path": file_path,
            "invoice_data": invoice_data.model_dump(),
            "created_at": datetime.now(timezone.utc)
        }
    )

    return str(invoice_id)


def get_invoice(user_id: ObjectId, invoice_id: str) -> dict | None:
    object_id = _to_object_id(invoice_id)

    if object_id is None:
        return None

    document = get_invoices_collection().find_one(
        {"_id": object_id, "user_id": user_id}
    )

    return _to_api(document) if document else None


def list_invoices(
    user_id: ObjectId,
    skip: int = 0,
    limit: int = 20
) -> tuple[list[dict], int]:
    collection = get_invoices_collection()

    query = {"user_id": user_id}

    cursor = (
        collection.find(query)
        .sort("created_at", DESCENDING)
        .skip(skip)
        .limit(limit)
    )

    return (
        [_to_api(document) for document in cursor],
        collection.count_documents(query)
    )


def delete_invoice(user_id: ObjectId, invoice_id: str) -> dict | None:
    """Delete an invoice and return the deleted document (or None)."""

    object_id = _to_object_id(invoice_id)

    if object_id is None:
        return None

    document = get_invoices_collection().find_one_and_delete(
        {"_id": object_id, "user_id": user_id}
    )

    return _to_api(document) if document else None
