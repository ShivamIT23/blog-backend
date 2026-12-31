from datetime import datetime, timezone
import re
from typing import List, Optional
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.errors import DuplicateKeyError
from app.database import db
from app.dependencies import get_admin_user
from app.schemas import SubscriberCreate, SubscriberOut

router = APIRouter(prefix="/subscribers", tags=["Subscribers"])

TOPIC_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,49}$")


def _normalize_topic(raw: str) -> str:
    topic = raw.strip().lower()
    if not TOPIC_RE.match(topic):
        raise HTTPException(
            status_code=400,
            detail="Invalid subscribed_for topic (use letters, numbers, '-' or '_').",
        )
    return topic


@router.post("/", response_model=SubscriberOut)
async def create_subscriber(payload: SubscriberCreate):
    email = payload.email.strip().lower()
    topic = _normalize_topic(payload.subscribed_for)
    now = datetime.now(timezone.utc)

    existing = await db.subscribers.find_one({"email": email, "subscribed_for": topic})
    if existing:
        return SubscriberOut(
            id=str(existing["_id"]),
            email=existing["email"],
            subscribed_for=existing["subscribed_for"],
            alreadySubscribed=True,
            createdAt=existing.get("createdAt", now),
        )

    doc = {
        "_id": ObjectId(),
        "email": email,
        "subscribed_for": topic,
        "createdAt": now,
    }
    try:
        await db.subscribers.insert_one(doc)
        return SubscriberOut(
            id=str(doc["_id"]),
            email=email,
            subscribed_for=topic,
            alreadySubscribed=False,
            createdAt=now,
        )
    except DuplicateKeyError:
        existing = await db.subscribers.find_one({"email": email, "subscribed_for": topic})
        return SubscriberOut(
            id=str(existing["_id"]),
            email=email,
            subscribed_for=topic,
            alreadySubscribed=True,
            createdAt=existing.get("createdAt", now),
        )


@router.get("/", response_model=List[SubscriberOut])
async def list_subscribers(
    subscribed_for: Optional[str] = Query(None),
    admin: dict = Depends(get_admin_user),
):
    query: dict = {}
    if subscribed_for:
        query["subscribed_for"] = _normalize_topic(subscribed_for)

    rows = await db.subscribers.find(query).sort("createdAt", -1).to_list(length=1000)
    return [
        SubscriberOut(
            id=str(r["_id"]),
            email=r["email"],
            subscribed_for=r["subscribed_for"],
            alreadySubscribed=True,
            createdAt=r.get("createdAt", datetime.now(timezone.utc)),
        )
        for r in rows
    ]
