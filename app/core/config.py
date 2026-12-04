import os
from dotenv import load_dotenv

load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

AI_MODEL = os.getenv(
    "AI_MODEL",
    "openrouter/free"
)

MONGODB_URI = os.getenv(
    "MONGODB_URI",
    "mongodb://localhost:27017"
)

MONGODB_DB = os.getenv(
    "MONGODB_DB",
    "invoice_ai"
)

SUPABASE_URL = os.getenv("SUPABASE_URL")

# Server-side secret key (sb_secret_... or the legacy service_role key).
# Never expose this to a browser / frontend.
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

# Supabase Storage bucket for the original invoice files
# (created automatically on startup if it doesn't exist).
SUPABASE_BUCKET = os.getenv("SUPABASE_BUCKET", "invoice-files")

# Frontend URLs allowed to call the API (CORS), comma-separated.
FRONTEND_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000"
    ).split(",")
    if origin.strip()
]

JWT_SECRET_KEY = os.getenv(
    "JWT_SECRET_KEY",
    
    )
JWT_ALGORITHM = os.getenv(
    "JWT_ALGORITHM",
    "HS256"
)

ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
)

if not OPENROUTER_API_KEY:
    raise RuntimeError(
        "OPENROUTER_API_KEY is missing. "
        "Please configure it in your .env file."
    )
if not SUPABASE_URL or not SUPABASE_KEY:
    raise RuntimeError(
        "SUPABASE_URL or SUPABASE_KEY is missing. "
        "Please configure them in your .env file."
    )
if not JWT_SECRET_KEY or len(JWT_SECRET_KEY) < 32:
    raise RuntimeError(
        "JWT_SECRET_KEY is missing or too short. "
        "Generate a secure secret key."
    )