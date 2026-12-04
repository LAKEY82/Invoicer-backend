from datetime import datetime

from pydantic import BaseModel

from app.schemas.invoice import ExtractedInvoice


class ProcessedInvoiceResponse(BaseModel):
    filename: str
    status: str

    # MongoDB id of the saved invoice (null if not saved)
    invoice_id: str | None = None

    invoice_data: ExtractedInvoice | None = None

    error: str | None = None


class StoredInvoice(BaseModel):
    id: str
    user_id: str
    filename: str
    file_type: str
    file_size: int
    file_sha256: str
    content_type: str | None = None

    # True if the original file is stored in Supabase Storage.
    # Get a link to it from GET /invoices/{id}/file
    has_file: bool = False

    invoice_data: ExtractedInvoice
    created_at: datetime


class InvoiceFileLink(BaseModel):
    url: str
    expires_in: int
    filename: str
    content_type: str | None = None


class StoredInvoiceList(BaseModel):
    total: int
    skip: int
    limit: int
    items: list[StoredInvoice]
