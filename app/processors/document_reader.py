"""
Turns any supported file into something an AI vision model can read:
page images (base64 data URLs) and/or plain text.

The file type is detected from the file's contents, so the filename
does not need an extension.

Supported:
- PDF and other PyMuPDF documents (XPS, EPUB, ...)  -> page images
- Images: JPG, PNG, WEBP, GIF, BMP, TIFF (multi-page), HEIC/HEIF, ICO ...
                                                     -> images
- Word (.docx)                                       -> text
- Excel (.xlsx / .xlsm)                              -> text
- Text files: TXT, CSV, JSON, XML, HTML, EML, MD ... -> text
"""

import base64
import io
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf
from PIL import Image, ImageSequence, UnidentifiedImageError

try:
    # Adds iPhone HEIC/HEIF photo support to Pillow
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass


# Resolution used when rendering document pages to images.
PDF_RENDER_DPI = 150

# Longest side (in pixels) an image is scaled down to before sending.
MAX_IMAGE_SIDE = 2000

# Upper limit on pages / frames sent to the AI for one invoice.
MAX_PAGES = 10

JPEG_QUALITY = 85

# Upper limit on characters of text sent to the AI.
MAX_TEXT_CHARS = 30000


class UnsupportedFileError(ValueError):
    """Raised when the file type cannot be read."""


@dataclass
class PreparedDocument:
    file_type: str
    images: list[str] = field(default_factory=list)
    text: str | None = None


# ---------------------------------------------------------------- images

def _image_to_data_url(image: Image.Image) -> str:
    image = image.convert("RGB")
    image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))

    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=JPEG_QUALITY)

    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")

    return f"data:image/jpeg;base64,{encoded}"


def _try_image(file_bytes: bytes) -> PreparedDocument | None:
    try:
        with Image.open(io.BytesIO(file_bytes)) as image:
            file_type = (image.format or "image").lower()

            # Multi-page TIFFs / animated GIFs: one image per frame
            images = [
                _image_to_data_url(frame.copy())
                for _, frame in zip(
                    range(MAX_PAGES),
                    ImageSequence.Iterator(image)
                )
            ]

            return PreparedDocument(file_type=file_type, images=images)

    except (UnidentifiedImageError, OSError):
        return None


# ------------------------------------------------- PDF & other documents

def _render_document(
    file_bytes: bytes,
    filetype: str
) -> PreparedDocument:
    images = []

    with pymupdf.open(stream=file_bytes, filetype=filetype) as document:
        for page in document.pages(0, min(len(document), MAX_PAGES)):
            pixmap = page.get_pixmap(dpi=PDF_RENDER_DPI)

            with Image.open(io.BytesIO(pixmap.tobytes("png"))) as image:
                images.append(_image_to_data_url(image))

    return PreparedDocument(file_type=filetype, images=images)


# ------------------------------------------------------- Office (zip) files

def _docx_to_text(file_bytes: bytes) -> str:
    import docx

    document = docx.Document(io.BytesIO(file_bytes))

    lines = [p.text for p in document.paragraphs if p.text.strip()]

    # Invoices often keep line items in tables
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            lines.append(" | ".join(cells))

    return "\n".join(lines)


def _xlsx_to_text(file_bytes: bytes) -> str:
    import openpyxl

    workbook = openpyxl.load_workbook(
        io.BytesIO(file_bytes),
        read_only=True,
        data_only=True
    )

    lines = []

    for sheet in workbook.worksheets:
        lines.append(f"# Sheet: {sheet.title}")

        for row in sheet.iter_rows(values_only=True):
            if any(value is not None for value in row):
                lines.append(
                    " | ".join("" if v is None else str(v) for v in row)
                )

    workbook.close()

    return "\n".join(lines)


def _try_office(file_bytes: bytes) -> PreparedDocument | None:
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as archive:
            names = set(archive.namelist())
    except zipfile.BadZipFile:
        return None

    if "word/document.xml" in names:
        return PreparedDocument(file_type="docx", text=_docx_to_text(file_bytes))

    if "xl/workbook.xml" in names:
        return PreparedDocument(file_type="xlsx", text=_xlsx_to_text(file_bytes))

    if "META-INF/container.xml" in names:
        return _render_document(file_bytes, "epub")

    if "[Content_Types].xml" in names and any(
        name.startswith("Documents/") for name in names
    ):
        return _render_document(file_bytes, "xps")

    return None


# ------------------------------------------------------------- text files

def _try_text(file_bytes: bytes) -> PreparedDocument | None:
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            text = file_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        # Latin-1 decodes anything, so only accept it if it looks like text
        text = file_bytes.decode("latin-1")

    if not text.strip():
        return None

    printable = sum(ch.isprintable() or ch in "\r\n\t" for ch in text)

    if printable / len(text) < 0.95:
        return None  # binary data, not text

    stripped = text.lstrip().lower()

    if stripped.startswith("<svg") or (
        stripped.startswith("<?xml") and "<svg" in stripped[:1000]
    ):
        return _render_document(file_bytes, "svg")

    return PreparedDocument(file_type="text", text=text)


# ------------------------------------------------------------- entry point

def prepare_document(
    file_bytes: bytes,
    filename: str | None = None
) -> PreparedDocument:
    """
    Detect the file type from its contents and convert it into
    images and/or text for the AI model.

    Raises UnsupportedFileError if the file cannot be read.
    """

    if not file_bytes:
        raise UnsupportedFileError("File is empty.")

    if file_bytes.startswith(b"%PDF"):
        return _render_document(file_bytes, "pdf")

    if file_bytes.startswith(b"PK"):
        office = _try_office(file_bytes)

        if office is not None:
            return office

        raise UnsupportedFileError(
            "Zip-based file type is not supported "
            "(supported: DOCX, XLSX, EPUB, XPS)."
        )

    image = _try_image(file_bytes)

    if image is not None:
        return image

    text = _try_text(file_bytes)

    if text is not None:
        return text

    extension = Path(filename or "").suffix.lower() or "unknown"

    raise UnsupportedFileError(
        f"Could not read this file (type: {extension}). "
        "Send a PDF, image, Word, Excel or text file."
    )
