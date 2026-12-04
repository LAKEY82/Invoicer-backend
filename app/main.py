import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import FRONTEND_ORIGINS
from app.api.auth_routes import router as auth_router
from app.database import mongodb, supabase_client


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: create MongoDB indexes. If MongoDB is down the API
    # still starts; invoices just won't be saved until it's back.
    try:
        mongodb.create_indexes()
        logger.info("Connected to MongoDB.")
    except Exception:
        logger.exception("Could not connect to MongoDB at startup.")

    # Make sure the Supabase Storage bucket for invoice files exists.
    # If Supabase is down, invoices are still saved, just without the file.
    try:
        supabase_client.ensure_bucket()
    except Exception:
        logger.exception("Could not set up the Supabase storage bucket.")

    yield

    # Shutdown
    mongodb.close()


app = FastAPI(
    title="Invoice AI Automation API",
    description=(
        "Upload invoices, extract invoice data "
        "using OCR and free AI models, and prepare "
        "structured data for Excel."
    ),
    version="1.0.0",
    lifespan=lifespan
)

# Allow the Next.js frontend (a different origin) to call this API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router,prefix="/api/v1")
app.include_router(auth_router,prefix="/api/v1")


def _mark_file_fields(node) -> None:
    """
    FastAPI describes uploaded files with `contentMediaType` (OpenAPI 3.1),
    which Swagger UI (/docs) shows as a text box inside a list of files.
    Adding `format: binary` makes /docs show a "Choose File" button instead.
    """

    if isinstance(node, dict):
        if (
            node.get("type") == "string"
            and node.get("contentMediaType") == "application/octet-stream"
        ):
            node.setdefault("format", "binary")

        for value in node.values():
            _mark_file_fields(value)

    elif isinstance(node, list):
        for value in node:
            _mark_file_fields(value)


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema

    schema = FastAPI.openapi(app)
    _mark_file_fields(schema)

    app.openapi_schema = schema
    return schema


app.openapi = custom_openapi


@app.get("/")
def root():

    return {
        "message": "Invoice AI API is running"
    }