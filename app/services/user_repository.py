from datetime import datetime, timezone
from pymongo.errors import DuplicateKeyError
from app.database.mongodb import get_database


def create_user(name: str, email: str, hashed_password: str):
    db = get_database()
    users = db["users"]

    document = {
        "name": name.strip(),
        "email": email.strip().lower(),
        "password_hash": hashed_password,
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }

    try:
        result = users.insert_one(document)
        document["_id"] = result.inserted_id
        return document
    except DuplicateKeyError:
        return None


def get_user_by_email(email: str):
    db = get_database()

    return db["users"].find_one({
        "email": email.strip().lower()
    })

def get_user_by_id(user_id):
    db = get_database()

    return db["users"].find_one({
        "_id": user_id
    })