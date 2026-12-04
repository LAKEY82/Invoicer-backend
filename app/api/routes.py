import hashlib
import logging

from datetime import date
from typing import Annotated, List

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from app.core.security import get_current_user
from app.database import invoice_repository
from app.database.mongodb import ping as mongodb_ping
from app.database.supabase_client import ping as supabase_ping

from app.processors.document_reader import (
    UnsupportedFileError,
    prepare_document
)

from app.services.ai_extractor import (
    extract_invoice_information
)

from app.services import file_storage
from app.services.invoice_stats import compute_stats

from app.schemas.api_response import (
    InvoiceFileLink,
    ProcessedInvoiceResponse,
    StoredInvoice,
    StoredInvoiceList
)


router = APIRouter()

logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 15 * 1024 * 1024  # 15 MB

# The logged-in user (MongoDB document) for endpoints that require login.
# Requests without a valid "Authorization: Bearer <token>" get 401/403.
CurrentUser = Annotated[dict, Depends(get_current_user)]


def _failed(filename: str, error: str) -> ProcessedInvoiceResponse:
    return ProcessedInvoiceResponse(
        filename=filename,
        status="failed",
        error=error
    )


def _process_invoice(
    user_id,
    filename: str,
    file_bytes: bytes
) -> ProcessedInvoiceResponse:
    """
    Pipeline for one uploaded invoice:
    validate -> detect type & convert -> AI extraction.

    The file type is detected from the contents, so `filename`
    is only a label and does not need an extension.
    """

    try:

        # STEP 1 — Validate file size
        if not file_bytes:
            return _failed(filename, "Uploaded file is empty.")

        if len(file_bytes) > MAX_FILE_SIZE:
            return _failed(filename, "File exceeds 15 MB limit.")

        # STEP 2 — Detect file type, convert to images and/or text
        try:
            document = prepare_document(file_bytes, filename)
        except UnsupportedFileError as error:
            return _failed(filename, str(error))

        if not document.images and not (document.text or "").strip():
            return _failed(filename, "No readable content found in file.")

        # STEP 3 — Send to OpenRouter AI model
        invoice_data = extract_invoice_information(
            invoice_images=document.images,
            invoice_text=document.text
        )

        invoice_id = invoice_repository.new_invoice_id()
        content_type = file_storage.content_type_for(document.file_type)

        # STEP 4 — Store the original file in Supabase Storage
        file_path = None

        try:
            file_path = file_storage.upload_invoice_file(
                user_id=str(user_id),
                invoice_id=str(invoice_id),
                filename=filename,
                file_bytes=file_bytes,
                content_type=content_type
            )
        except Exception:
            # The invoice data is still saved; only the file is missing.
            logger.exception(
                "Failed to store file in Supabase Storage: %s",
                filename
            )

        # STEP 5 — Save the invoice data to MongoDB
        try:
            saved_id = invoice_repository.save_invoice(
                invoice_id=invoice_id,
                user_id=user_id,
                filename=filename,
                file_type=document.file_type,
                file_size=len(file_bytes),
                file_sha256=hashlib.sha256(file_bytes).hexdigest(),
                content_type=content_type,
                file_path=file_path,
                invoice_data=invoice_data
            )
        except Exception:
            logger.exception(
                "Failed to save invoice to MongoDB: %s",
                filename
            )

            # Don't leave an orphan file in storage.
            if file_path:
                try:
                    file_storage.delete_invoice_file(file_path)
                except Exception:
                    logger.exception("Failed to clean up file: %s", file_path)

            # Still return the extracted data so the AI work isn't lost.
            return ProcessedInvoiceResponse(
                filename=filename,
                status="success",
                invoice_data=invoice_data,
                error="Invoice extracted but could not be saved to the database."
            )

        # STEP 6 — Return successful result
        return ProcessedInvoiceResponse(
            filename=filename,
            status="success",
            invoice_id=saved_id,
            invoice_data=invoice_data,
            error=(
                None if file_path else
                "Invoice saved, but the original file could not be stored."
            )
        )

    except Exception:

        # Log technical error for developer,
        # without exposing internal details to client.
        logger.exception(
            "Failed to process invoice: %s",
            filename
        )

        return _failed(
            filename,
            "Invoice processing failed. Please try again."
        )


@router.get("/health")
def health_check():

    return {
        "status": "healthy",
        "service": "invoice-ai-api",
        "database": "connected" if mongodb_ping() else "unavailable",
        "file_storage": "connected" if supabase_ping() else "unavailable"
    }


@router.post(
    "/invoices/extract",
    response_model=List[ProcessedInvoiceResponse]
)
def upload_and_extract_invoices(
    current_user: CurrentUser,
    files: List[UploadFile] = File(...)
):
    """
    Upload one or more invoice files (multipart/form-data, field "files").

    Accepts PDF, images (JPG, PNG, WEBP, HEIC, TIFF...), Word, Excel
    and text files. The type is detected from the file's contents.
    """

    results = []

    for file in files:

        filename = file.filename or "unknown"

        try:
            # Read at most 1 byte over the limit, so a huge upload
            # isn't loaded fully into memory just to be rejected.
            file_bytes = file.file.read(MAX_FILE_SIZE + 1)
        finally:
            file.file.close()

        results.append(
            _process_invoice(current_user["_id"], filename, file_bytes)
        )

    return results


# ------------------------------------------------- stored invoices (MongoDB)

@router.get(
    "/invoices",
    response_model=StoredInvoiceList
)
def list_stored_invoices(
    current_user: CurrentUser,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100)
):
    """List your saved invoices, newest first."""

    items, total = invoice_repository.list_invoices(
        user_id=current_user["_id"],
        skip=skip,
        limit=limit
    )

    return StoredInvoiceList(
        total=total,
        skip=skip,
        limit=limit,
        items=items
    )


# Registered before /invoices/{invoice_id} so "stats" isn't read as an id.
@router.get("/invoices/stats")
def get_invoice_stats(
    current_user: CurrentUser,
    currency: str | None = Query(
        None,
        description="Currency code, e.g. USD. Defaults to your most used currency. "
                    "Send an empty value for invoices with no currency."
    ),
    start: date | None = Query(None, description="First day (YYYY-MM-DD), inclusive"),
    end: date | None = Query(None, description="Last day (YYYY-MM-DD), inclusive")
):
    """
    Income statistics for the dashboard: totals, monthly, daily and
    yearly income, and top suppliers. One currency at a time.
    """

    if start and end and start > end:
        raise HTTPException(status_code=422, detail="start must be before end.")

    return compute_stats(
        user_id=current_user["_id"],
        currency=currency,
        start=start,
        end=end
    )


@router.get(
    "/invoices/{invoice_id}",
    response_model=StoredInvoice
)
def get_stored_invoice(invoice_id: str, current_user: CurrentUser):
    """Get one of your saved invoices by its id."""

    invoice = invoice_repository.get_invoice(current_user["_id"], invoice_id)

    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")

    return invoice


@router.get(
    "/invoices/{invoice_id}/file",
    response_model=InvoiceFileLink
)
def get_invoice_file_link(
    invoice_id: str,
    current_user: CurrentUser,
    download: bool = Query(False, description="Force a download instead of viewing")
):
    """
    Get a temporary link (valid 1 hour) to the original uploaded file,
    stored in Supabase Storage.
    """

    invoice = invoice_repository.get_invoice(current_user["_id"], invoice_id)

    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")

    if not invoice.get("file_path"):
        raise HTTPException(
            status_code=404,
            detail="The original file is not stored for this invoice."
        )

    try:
        url = file_storage.create_file_url(
            invoice["file_path"],
            download_name=invoice["filename"] if download else None
        )
    except Exception:
        logger.exception("Failed to create file link: %s", invoice["file_path"])
        raise HTTPException(
            status_code=503,
            detail="File storage is unavailable. Please try again later."
        )

    return InvoiceFileLink(
        url=url,
        expires_in=file_storage.SIGNED_URL_SECONDS,
        filename=invoice["filename"],
        content_type=invoice.get("content_type")
    )


@router.delete(
    "/invoices/{invoice_id}",
    status_code=204
)
def delete_stored_invoice(invoice_id: str, current_user: CurrentUser):
    """Delete one of your saved invoices and its stored file."""

    deleted = invoice_repository.delete_invoice(current_user["_id"], invoice_id)

    if deleted is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")

    if deleted.get("file_path"):
        try:
            file_storage.delete_invoice_file(deleted["file_path"])
        except Exception:
            # The invoice is already gone; just log the leftover file.
            logger.exception(
                "Invoice deleted but file removal failed: %s",
                deleted["file_path"]
            )
