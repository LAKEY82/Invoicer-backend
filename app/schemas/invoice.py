from typing import Optional
from pydantic import BaseModel, Field


class SupplierInfo(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    tax_id: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None


class InvoiceItem(BaseModel):
    description: Optional[str] = None
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    total: Optional[float] = None


class InvoiceDetails(BaseModel):
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    currency: Optional[str] = None


class InvoiceTotals(BaseModel):
    subtotal: Optional[float] = None
    tax: Optional[float] = None
    discount: Optional[float] = None
    total: Optional[float] = None


class ExtractedInvoice(BaseModel):
    supplier: SupplierInfo = Field(
        default_factory=SupplierInfo
    )

    invoice: InvoiceDetails = Field(
        default_factory=InvoiceDetails
    )

    items: list[InvoiceItem] = Field(
        default_factory=list
    )

    totals: InvoiceTotals = Field(
        default_factory=InvoiceTotals
    )