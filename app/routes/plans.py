from datetime import datetime, timezone
import re
from typing import List
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.errors import DuplicateKeyError
from app.database import db
from app.dependencies import get_admin_user
from app.schemas import PlanCreate, PlanOut, PlanUpdate

router = APIRouter(prefix="/plans", tags=["Plans"])

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,59}$")

DEFAULT_PLANS = [
    {
        "slug": "individual",
        "name": "Individual",
        "price": 0.0,
        "currency": "INR",
        "currencySymbol": "₹",
        "period": "/mo",
        "description": "For independent writers, developers, and bloggers.",
        "features": [
            "Free name.paidpen.shivam-gupta.in subdomain",
            "1-click Google AdSense application",
            "1 published post per day",
            "Private views, redirects & estimated ad money",
        ],
        "ctaLabel": "Create free blog",
        "ctaLink": "/register",
        "highlighted": False,
        "active": True,
        "order": 1,
    },
    {
        "slug": "organization-pro",
        "name": "Organization & Pro Domain",
        "price": 749.0,
        "currency": "INR",
        "currencySymbol": "₹",
        "period": "/mo",
        "description": "For teams and publications scaling content and revenue.",
        "features": [
            "Up to 3 published posts per day (after review)",
            "Custom subdomain / domain request support",
            "Priority Google AdSense review & API publishing",
            "Everything in Individual",
        ],
        "ctaLabel": "Upgrade in My Profile",
        "ctaLink": "/dashboard",
        "highlighted": True,
        "active": True,
        "order": 2,
    },
]


def _normalize_slug(raw: str) -> str:
    slug = raw.strip().lower()
    if not SLUG_RE.match(slug):
        raise HTTPException(
            status_code=400,
            detail="Invalid slug (use lowercase letters, numbers, '-' or '_').",
        )
    return slug


def _clean_features(features: List[str]) -> List[str]:
    return [f.strip() for f in features if f and f.strip()]


def _serialize(doc: dict) -> PlanOut:
    return PlanOut(
        id=str(doc["_id"]),
        slug=doc["slug"],
        name=doc["name"],
        price=float(doc.get("price", 0)),
        currency=doc.get("currency", "INR"),
        currencySymbol=doc.get("currencySymbol", "₹"),
        period=doc.get("period", "/mo"),
        description=doc.get("description", ""),
        features=doc.get("features", []),
        ctaLabel=doc.get("ctaLabel", "Get started"),
        ctaLink=doc.get("ctaLink", "/register"),
        highlighted=bool(doc.get("highlighted", False)),
        active=bool(doc.get("active", True)),
        order=int(doc.get("order", 0)),
        updatedAt=doc.get("updatedAt"),
    )


async def _ensure_default_plans() -> None:
    count = await db.plans.count_documents({})
    if count > 0:
        return
    now = datetime.now(timezone.utc)
    for item in DEFAULT_PLANS:
        doc = {**item, "_id": ObjectId(), "updatedAt": now}
        try:
            await db.plans.insert_one(doc)
        except DuplicateKeyError:
            pass


@router.get("/", response_model=List[PlanOut])
async def list_plans(include_inactive: bool = Query(False)):
    await _ensure_default_plans()
    query = {} if include_inactive else {"active": True}
    rows = await db.plans.find(query).sort([("order", 1), ("price", 1)]).to_list(length=100)
    return [_serialize(r) for r in rows]


@router.post("/", response_model=PlanOut)
async def create_plan(payload: PlanCreate, admin: dict = Depends(get_admin_user)):
    slug = _normalize_slug(payload.slug)
    now = datetime.now(timezone.utc)
    doc = {
        "_id": ObjectId(),
        "slug": slug,
        "name": payload.name.strip(),
        "price": float(payload.price),
        "currency": payload.currency.strip().upper(),
        "currencySymbol": payload.currencySymbol.strip(),
        "period": payload.period.strip(),
        "description": payload.description.strip(),
        "features": _clean_features(payload.features),
        "ctaLabel": payload.ctaLabel.strip(),
        "ctaLink": payload.ctaLink.strip(),
        "highlighted": payload.highlighted,
        "active": payload.active,
        "order": payload.order,
        "updatedAt": now,
    }
    try:
        await db.plans.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="A plan with this slug already exists.")
    return _serialize(doc)


@router.put("/{plan_id}", response_model=PlanOut)
async def update_plan(
    plan_id: str,
    payload: PlanUpdate,
    admin: dict = Depends(get_admin_user),
):
    if not ObjectId.is_valid(plan_id):
        raise HTTPException(status_code=400, detail="Invalid plan ID.")

    updates: dict = {}
    data = payload.model_dump(exclude_unset=True)
    if "slug" in data and data["slug"] is not None:
        updates["slug"] = _normalize_slug(data["slug"])
    if "name" in data and data["name"] is not None:
        updates["name"] = data["name"].strip()
    if "price" in data and data["price"] is not None:
        updates["price"] = float(data["price"])
    if "currency" in data and data["currency"] is not None:
        updates["currency"] = data["currency"].strip().upper()
    if "currencySymbol" in data and data["currencySymbol"] is not None:
        updates["currencySymbol"] = data["currencySymbol"].strip()
    if "period" in data and data["period"] is not None:
        updates["period"] = data["period"].strip()
    if "description" in data and data["description"] is not None:
        updates["description"] = data["description"].strip()
    if "features" in data and data["features"] is not None:
        updates["features"] = _clean_features(data["features"])
    if "ctaLabel" in data and data["ctaLabel"] is not None:
        updates["ctaLabel"] = data["ctaLabel"].strip()
    if "ctaLink" in data and data["ctaLink"] is not None:
        updates["ctaLink"] = data["ctaLink"].strip()
    if "highlighted" in data and data["highlighted"] is not None:
        updates["highlighted"] = bool(data["highlighted"])
    if "active" in data and data["active"] is not None:
        updates["active"] = bool(data["active"])
    if "order" in data and data["order"] is not None:
        updates["order"] = int(data["order"])

    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided to update.")

    updates["updatedAt"] = datetime.now(timezone.utc)
    try:
        res = await db.plans.find_one_and_update(
            {"_id": ObjectId(plan_id)},
            {"$set": updates},
            return_document=True,
        )
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="A plan with this slug already exists.")

    if not res:
        raise HTTPException(status_code=404, detail="Plan not found.")
    return _serialize(res)


@router.delete("/{plan_id}")
async def delete_plan(plan_id: str, admin: dict = Depends(get_admin_user)):
    if not ObjectId.is_valid(plan_id):
        raise HTTPException(status_code=400, detail="Invalid plan ID.")
    res = await db.plans.delete_one({"_id": ObjectId(plan_id)})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Plan not found.")
    return {"deleted": True, "id": plan_id}
