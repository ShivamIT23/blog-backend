from fastapi import Depends, HTTPException, Header, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
import os
from typing import Optional
from app.database import db
from app.auth import SECRET_KEY, ALGORITHM, hash_api_key

security = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # 1. API Key authentication (for OpenBot / AI agents)
    if x_api_key:
        key_hash = hash_api_key(x_api_key.strip())
        user = await db.users.find_one({"api_key_hash": key_hash})
        if user is None:
            raise credentials_exception
        return user

    # 2. Bearer JWT authentication (standard web users)
    if not credentials or not credentials.credentials:
        raise credentials_exception

    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = await db.users.find_one({"email": email})
    if user is None:
        raise credentials_exception

    return user


async def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
) -> Optional[dict]:
    """Return the authenticated user if a valid token/key is sent, else None."""
    if not credentials and not x_api_key:
        return None
    try:
        return await get_current_user(credentials=credentials, x_api_key=x_api_key)
    except HTTPException:
        return None


async def get_admin_user(current_user: dict = Depends(get_current_user)):
    admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    is_admin = bool(current_user.get("isAdmin", False)) or (
        bool(admin_email) and current_user.get("email", "").lower() == admin_email
    )
    if not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return current_user
