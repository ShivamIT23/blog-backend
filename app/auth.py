from datetime import datetime, timedelta, timezone
import hashlib
import os
import secrets
from dotenv import load_dotenv
from jose import jwt

load_dotenv()

SECRET_KEY = os.getenv("JWT_SECRET")
if not SECRET_KEY:
    raise RuntimeError("JWT_SECRET environment variable must be set")

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_DAYS = 30


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(days=ACCESS_TOKEN_EXPIRE_DAYS)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def generate_api_key() -> tuple[str, str, str]:
    """Return (plaintext_key, key_hash, display_prefix). Plaintext is shown once."""
    raw = secrets.token_urlsafe(32)
    plaintext = f"ss_live_{raw}"
    key_hash = hash_api_key(plaintext)
    prefix = plaintext[:14]
    return plaintext, key_hash, prefix


def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()
