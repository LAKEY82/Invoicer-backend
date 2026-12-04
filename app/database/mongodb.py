from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.collection import Collection
from pymongo.database import Database

from app.core.config import MONGODB_DB, MONGODB_URI


# One shared client for the whole app. MongoClient keeps its own
# connection pool and connects lazily on the first query.
client: MongoClient = MongoClient(
    MONGODB_URI,
    serverSelectionTimeoutMS=5000,
    tz_aware=True
)


def get_database() -> Database:
    return client[MONGODB_DB]


def get_invoices_collection() -> Collection:
    return get_database()["invoices"]


def create_indexes() -> None:
    # MongoDB stores users and invoice data.
    # (Supabase only stores the original uploaded files.)

    invoices = get_invoices_collection()

    # Every invoice query is filtered by owner, so user_id leads each index.
    invoices.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    invoices.create_index([("user_id", ASCENDING), ("file_sha256", ASCENDING)])
    invoices.create_index(
        [("user_id", ASCENDING), ("invoice_data.invoice.invoice_number", ASCENDING)]
    )
    invoices.create_index(
        [("user_id", ASCENDING), ("invoice_data.supplier.name", ASCENDING)]
    )

    # Prevent duplicate user accounts with the same email.
    get_database()["users"].create_index("email", unique=True)


def ping() -> bool:
    try:
        client.admin.command("ping")
        return True
    except Exception:
        return False


def close() -> None:
    client.close()
