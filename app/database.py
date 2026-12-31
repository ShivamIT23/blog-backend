from urllib.parse import quote_plus
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv
import os

load_dotenv()


def build_mongo_uri() -> str:
    """
    Build MongoDB / Azure DocumentDB connection URI.
    If MONGO_CLUSTER_NAME is set, constructs the Azure DocumentDB (MongoDB API) URI
    using MONGO_USER and MONGO_PASSWORD cleanly (URL-encoded).
    Otherwise falls back to MONGO_URI.
    """
    cluster_name = os.getenv("MONGO_CLUSTER_NAME", "").strip()
    if cluster_name:
        user = quote_plus(os.getenv("MONGO_USER", "").strip())
        password = quote_plus(os.getenv("MONGO_PASSWORD", "").strip())
        host = os.getenv("MONGO_HOST", f"{cluster_name}.mongocluster.cosmos.azure.com").strip()
        auth = f"{user}:{password}@" if user or password else ""
        return (
            f"mongodb+srv://{auth}{host}/"
            "?tls=true&authMechanism=SCRAM-SHA-256&retrywrites=false&maxIdleTimeMS=120000"
        )
    return os.getenv("MONGO_URI", "mongodb://localhost:27017").strip()


MONGO_URI = build_mongo_uri()
DB_NAME = os.getenv("DB_NAME", "blog")

client = AsyncIOMotorClient(MONGO_URI)
db = client[DB_NAME]


async def ensure_indexes() -> None:
    """Create indexes required for uniqueness and fast queries."""
    await db.users.create_index("email", unique=True)
    await db.users.create_index("username", unique=True, sparse=True)
    await db.users.create_index("subdomain", unique=True, sparse=True)
    await db.users.create_index("api_key_hash", unique=True, sparse=True)
    await db.posts.create_index([("date", -1)])
    await db.posts.create_index([("owner_id", 1), ("date", -1)])
    await db.posts.create_index("category")
    await db.posts.create_index("postType")
    await db.posts.create_index("slug", unique=True, sparse=True)
    await db.comments.create_index([("post_id", 1), ("date", -1)])
    await db.books.create_index([("createdAt", -1)])
    await db.books.create_index([("owner_id", 1), ("createdAt", -1)])
    await db.chapters.create_index([("book_id", 1), ("order", 1)])
    await db.book_purchases.create_index([("book_id", 1), ("user_id", 1)], unique=True)
    await db.subscribers.create_index([("email", 1), ("subscribed_for", 1)], unique=True)
    await db.daily_quotas.create_index([("user_id", 1), ("day", 1)], unique=True)
    await db.plans.create_index("slug", unique=True)
    await db.plans.create_index([("order", 1)])
