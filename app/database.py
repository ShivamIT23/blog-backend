from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv
import os

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("DB_NAME", "blog")

client = AsyncIOMotorClient(MONGO_URI)
db = client[DB_NAME]


async def ensure_indexes() -> None:
    """Create indexes required for uniqueness and fast queries."""
    await db.users.create_index("email", unique=True)
    await db.users.create_index("username", unique=True, sparse=True)
    await db.users.create_index("api_key_hash", unique=True, sparse=True)
    await db.posts.create_index([("date", -1)])
    await db.posts.create_index([("owner_id", 1), ("date", -1)])
    await db.posts.create_index("category")
    await db.posts.create_index("slug", unique=True, sparse=True)
    await db.daily_quotas.create_index([("user_id", 1), ("day", 1)], unique=True)
