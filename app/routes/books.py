from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.errors import DuplicateKeyError
from app.database import db
from app.dependencies import get_current_user, get_optional_user
from app.schemas import (
    BookCreate,
    BookDetailOut,
    BookEarningsSummary,
    BookOut,
    BookUpdate,
    ChapterCreate,
    ChapterOut,
    ChapterUpdate,
)
from app.utils import (
    DEFAULT_AVATAR_URL,
    calculate_read_time,
    sanitize_url,
    slugify,
    strip_html,
)

router = APIRouter(prefix="/books", tags=["Books"])

PLATFORM_FEE_RATE = 0.15  # PaidPen keeps 15%, author keeps 85%
DEFAULT_BOOK_COVER = (
    "https://res.cloudinary.com/dlovcfdar/image/upload/v1752399516/education_jyfggg.jpg"
)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


async def _batch_user_map(owner_ids: list[str]) -> Dict[str, Dict[str, Any]]:
    valid_ids = [ObjectId(oid) for oid in set(owner_ids) if ObjectId.is_valid(oid)]
    user_map: Dict[str, Dict[str, Any]] = {}
    if not valid_ids:
        return user_map
    async for user in db.users.find({"_id": {"$in": valid_ids}}):
        user_map[str(user["_id"])] = {
            "name": user.get("name", "Unknown Author"),
            "username": user.get("username", ""),
            "photo": user.get("photo", DEFAULT_AVATAR_URL),
        }
    return user_map


async def _find_book(book_id: str) -> dict:
    book = None
    if ObjectId.is_valid(book_id):
        book = await db.books.find_one({"_id": ObjectId(book_id)})
    if not book:
        book = await db.books.find_one({"slug": book_id})
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    return book


async def _has_unlocked(book_id: str, user_id: Optional[str]) -> bool:
    if not user_id:
        return False
    found = await db.book_purchases.find_one({"book_id": book_id, "user_id": user_id})
    return bool(found)


def _serialize_chapter(
    ch: dict,
    book: dict,
    *,
    is_owner: bool,
    unlocked: bool,
    include_content: bool = False,
) -> ChapterOut:
    now = _now_utc()
    publish_at = _as_utc(ch.get("publishAt"))
    is_scheduled = bool(publish_at and publish_at > now)
    is_published = not is_scheduled

    is_paid_book = book.get("pricing") == "paid" and float(book.get("price", 0)) > 0
    is_locked = False
    if not is_owner:
        if is_scheduled:
            is_locked = True
        elif is_paid_book and not ch.get("isFreePreview", False) and not unlocked:
            is_locked = True

    content_out = None
    if include_content and not is_locked:
        content_out = ch.get("content", "")

    plain = strip_html(ch.get("content", ""))
    words = len(plain.split()) if plain else 0

    return ChapterOut(
        id=str(ch["_id"]),
        book_id=ch["book_id"],
        title=ch["title"],
        order=int(ch.get("order", 1)),
        isFreePreview=bool(ch.get("isFreePreview", False)),
        publishAt=publish_at,
        isPublished=is_published,
        isScheduled=is_scheduled,
        isLocked=is_locked,
        content=content_out,
        wordCount=words,
        readTime=ch.get("readTime") or calculate_read_time(ch.get("content", "")),
        createdAt=_as_utc(ch.get("createdAt")) or now,
    )


async def _serialize_book(
    book: dict,
    owner: Dict[str, Any],
    *,
    viewer_id: Optional[str] = None,
    include_revenue: bool = False,
) -> BookOut:
    bid = str(book["_id"])
    now = _now_utc()
    is_owner = bool(viewer_id and viewer_id == book["owner_id"])
    unlocked = is_owner or book.get("pricing") == "free" or await _has_unlocked(bid, viewer_id)

    total_chapters = await db.chapters.count_documents({"book_id": bid})
    published_chapters = await db.chapters.count_documents(
        {
            "book_id": bid,
            "$or": [
                {"publishAt": None},
                {"publishAt": {"$exists": False}},
                {"publishAt": {"$lte": now}},
            ],
        }
    )

    gross_rev = None
    fee = None
    net_earn = None
    sales_count = int(book.get("salesCount", 0))
    if include_revenue and is_owner:
        gross_rev = round(float(book.get("grossRevenue", 0.0)), 2)
        fee = round(float(book.get("platformFee", 0.0)), 2)
        net_earn = round(float(book.get("authorEarnings", 0.0)), 2)

    return BookOut(
        id=bid,
        title=book["title"],
        slug=book["slug"],
        description=book.get("description", ""),
        genre=book.get("genre", "Fiction"),
        coverImage=book.get("coverImage") or DEFAULT_BOOK_COVER,
        pricing=book.get("pricing", "free"),
        price=round(float(book.get("price", 0.0)), 2),
        status=book.get("status", "ongoing"),
        owner_id=book["owner_id"],
        owner_name=owner.get("name", "Unknown Author"),
        owner_username=owner.get("username", ""),
        owner_photo=owner.get("photo", DEFAULT_AVATAR_URL),
        chapterCount=total_chapters,
        publishedChapterCount=published_chapters,
        salesCount=sales_count,
        unlocked=unlocked,
        isOwner=is_owner,
        createdAt=_as_utc(book.get("createdAt")) or now,
        grossRevenue=gross_rev,
        platformFee=fee,
        authorEarnings=net_earn,
    )


@router.get("/", response_model=List[BookOut])
async def list_books(
    skip: int = Query(0, ge=0),
    limit: int = Query(24, ge=1, le=100),
    genre: Optional[str] = Query(None),
    pricing: Optional[str] = Query(None, pattern="^(all|free|paid)$"),
    search: Optional[str] = Query(None),
    viewer: Optional[dict] = Depends(get_optional_user),
):
    query: dict = {}
    if genre and genre != "All":
        query["genre"] = genre
    if pricing and pricing != "all":
        query["pricing"] = pricing
    if search and search.strip():
        esc = re.escape(search.strip())
        query["$or"] = [
            {"title": {"$regex": esc, "$options": "i"}},
            {"description": {"$regex": esc, "$options": "i"}},
            {"genre": {"$regex": esc, "$options": "i"}},
        ]

    raw_books = await db.books.find(query).sort("createdAt", -1).skip(skip).limit(limit).to_list(length=limit)
    user_map = await _batch_user_map([b["owner_id"] for b in raw_books])
    viewer_id = str(viewer["_id"]) if viewer else None
    default_owner = {"name": "Unknown Author", "username": "", "photo": DEFAULT_AVATAR_URL}

    return [
        await _serialize_book(b, user_map.get(b["owner_id"], default_owner), viewer_id=viewer_id)
        for b in raw_books
    ]


@router.get("/mine/earnings", response_model=BookEarningsSummary)
async def get_my_book_earnings(current_user: dict = Depends(get_current_user)):
    uid = str(current_user["_id"])
    total_books = 0
    total_sales = 0
    gross = 0.0
    fee = 0.0
    net = 0.0

    async for b in db.books.find({"owner_id": uid}):
        total_books += 1
        total_sales += int(b.get("salesCount", 0))
        gross += float(b.get("grossRevenue", 0.0))
        fee += float(b.get("platformFee", 0.0))
        net += float(b.get("authorEarnings", 0.0))

    return BookEarningsSummary(
        totalBooks=total_books,
        totalSales=total_sales,
        grossRevenue=round(gross, 2),
        platformFeeRate=PLATFORM_FEE_RATE,
        platformFee=round(fee, 2),
        netAuthorEarnings=round(net, 2),
    )


@router.get("/mine", response_model=List[BookOut])
async def list_my_books(current_user: dict = Depends(get_current_user)):
    uid = str(current_user["_id"])
    owner = {
        "name": current_user.get("name", "Unknown Author"),
        "username": current_user.get("username", ""),
        "photo": current_user.get("photo", DEFAULT_AVATAR_URL),
    }
    raw_books = await db.books.find({"owner_id": uid}).sort("createdAt", -1).to_list(length=100)
    return [
        await _serialize_book(b, owner, viewer_id=uid, include_revenue=True)
        for b in raw_books
    ]


@router.post("/", response_model=BookOut)
async def create_book(payload: BookCreate, current_user: dict = Depends(get_current_user)):
    oid = ObjectId()
    price = round(float(payload.price), 2) if payload.pricing == "paid" else 0.0
    if payload.pricing == "paid" and price <= 0:
        raise HTTPException(status_code=400, detail="Paid books must have a price greater than 0.")

    doc = {
        "_id": oid,
        "title": payload.title.strip(),
        "slug": f"{slugify(payload.title)}-{str(oid)[-6:]}",
        "description": payload.description.strip(),
        "genre": payload.genre.strip() or "Fiction",
        "coverImage": sanitize_url(payload.coverImage) or DEFAULT_BOOK_COVER,
        "pricing": payload.pricing,
        "price": price,
        "status": payload.status,
        "owner_id": str(current_user["_id"]),
        "salesCount": 0,
        "grossRevenue": 0.0,
        "platformFee": 0.0,
        "authorEarnings": 0.0,
        "createdAt": _now_utc(),
    }
    await db.books.insert_one(doc)
    owner = {
        "name": current_user.get("name", "Unknown Author"),
        "username": current_user.get("username", ""),
        "photo": current_user.get("photo", DEFAULT_AVATAR_URL),
    }
    return await _serialize_book(doc, owner, viewer_id=str(current_user["_id"]), include_revenue=True)


@router.get("/{book_id}", response_model=BookDetailOut)
async def get_book_detail(
    book_id: str,
    viewer: Optional[dict] = Depends(get_optional_user),
):
    book = await _find_book(book_id)
    bid = str(book["_id"])
    viewer_id = str(viewer["_id"]) if viewer else None
    is_owner = bool(viewer_id and viewer_id == book["owner_id"])
    unlocked = is_owner or book.get("pricing") == "free" or await _has_unlocked(bid, viewer_id)

    user_map = await _batch_user_map([book["owner_id"]])
    owner = user_map.get(
        book["owner_id"],
        {"name": "Unknown Author", "username": "", "photo": DEFAULT_AVATAR_URL},
    )
    base = await _serialize_book(book, owner, viewer_id=viewer_id, include_revenue=is_owner)

    raw_chapters = await db.chapters.find({"book_id": bid}).sort("order", 1).to_list(length=500)
    chapters = [
        _serialize_chapter(ch, book, is_owner=is_owner, unlocked=unlocked, include_content=False)
        for ch in raw_chapters
    ]
    return BookDetailOut(**base.model_dump(), chapters=chapters)


@router.put("/{book_id}", response_model=BookOut)
async def update_book(
    book_id: str,
    payload: BookUpdate,
    current_user: dict = Depends(get_current_user),
):
    book = await _find_book(book_id)
    if book["owner_id"] != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="You are not the author of this book.")

    updates: dict = {}
    if payload.title is not None:
        updates["title"] = payload.title.strip()
    if payload.description is not None:
        updates["description"] = payload.description.strip()
    if payload.genre is not None:
        updates["genre"] = payload.genre.strip()
    if payload.coverImage is not None:
        updates["coverImage"] = sanitize_url(payload.coverImage) or DEFAULT_BOOK_COVER
    if payload.status is not None:
        updates["status"] = payload.status

    new_pricing = payload.pricing or book.get("pricing", "free")
    new_price = payload.price if payload.price is not None else float(book.get("price", 0.0))
    if new_pricing == "free":
        updates["pricing"] = "free"
        updates["price"] = 0.0
    else:
        if new_price <= 0:
            raise HTTPException(status_code=400, detail="Paid books must have a price greater than 0.")
        updates["pricing"] = "paid"
        updates["price"] = round(float(new_price), 2)

    await db.books.update_one({"_id": book["_id"]}, {"$set": updates})
    saved = await db.books.find_one({"_id": book["_id"]})
    owner = {
        "name": current_user.get("name", "Unknown Author"),
        "username": current_user.get("username", ""),
        "photo": current_user.get("photo", DEFAULT_AVATAR_URL),
    }
    return await _serialize_book(saved, owner, viewer_id=str(current_user["_id"]), include_revenue=True)


@router.delete("/{book_id}")
async def delete_book(book_id: str, current_user: dict = Depends(get_current_user)):
    book = await _find_book(book_id)
    if book["owner_id"] != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="You are not the author of this book.")
    bid = str(book["_id"])
    await db.chapters.delete_many({"book_id": bid})
    await db.books.delete_one({"_id": book["_id"]})
    return {"message": "Book deleted"}


@router.post("/{book_id}/chapters", response_model=ChapterOut)
async def add_chapter(
    book_id: str,
    payload: ChapterCreate,
    current_user: dict = Depends(get_current_user),
):
    book = await _find_book(book_id)
    if book["owner_id"] != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="Only the author can add chapters.")

    bid = str(book["_id"])
    if payload.order is None:
        last = await db.chapters.find({"book_id": bid}).sort("order", -1).limit(1).to_list(length=1)
        order = int(last[0]["order"]) + 1 if last else 1
    else:
        order = int(payload.order)

    doc = {
        "_id": ObjectId(),
        "book_id": bid,
        "title": payload.title.strip(),
        "content": payload.content,
        "order": order,
        "isFreePreview": bool(payload.isFreePreview),
        "publishAt": _as_utc(payload.publishAt),
        "readTime": calculate_read_time(payload.content),
        "createdAt": _now_utc(),
    }
    await db.chapters.insert_one(doc)
    return _serialize_chapter(doc, book, is_owner=True, unlocked=True, include_content=True)


@router.get("/{book_id}/chapters/{chapter_id}", response_model=ChapterOut)
async def get_chapter(
    book_id: str,
    chapter_id: str,
    viewer: Optional[dict] = Depends(get_optional_user),
):
    book = await _find_book(book_id)
    if not ObjectId.is_valid(chapter_id):
        raise HTTPException(status_code=400, detail="Invalid chapter ID")
    ch = await db.chapters.find_one({"_id": ObjectId(chapter_id), "book_id": str(book["_id"])})
    if not ch:
        raise HTTPException(status_code=404, detail="Chapter not found")

    viewer_id = str(viewer["_id"]) if viewer else None
    is_owner = bool(viewer_id and viewer_id == book["owner_id"])
    unlocked = is_owner or book.get("pricing") == "free" or await _has_unlocked(str(book["_id"]), viewer_id)
    return _serialize_chapter(ch, book, is_owner=is_owner, unlocked=unlocked, include_content=True)


@router.put("/{book_id}/chapters/{chapter_id}", response_model=ChapterOut)
async def update_chapter(
    book_id: str,
    chapter_id: str,
    payload: ChapterUpdate,
    current_user: dict = Depends(get_current_user),
):
    book = await _find_book(book_id)
    if book["owner_id"] != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="Only the author can edit chapters.")
    if not ObjectId.is_valid(chapter_id):
        raise HTTPException(status_code=400, detail="Invalid chapter ID")

    ch = await db.chapters.find_one({"_id": ObjectId(chapter_id), "book_id": str(book["_id"])})
    if not ch:
        raise HTTPException(status_code=404, detail="Chapter not found")

    updates: dict = {}
    if payload.title is not None:
        updates["title"] = payload.title.strip()
    if payload.content is not None:
        updates["content"] = payload.content
        updates["readTime"] = calculate_read_time(payload.content)
    if payload.order is not None:
        updates["order"] = int(payload.order)
    if payload.isFreePreview is not None:
        updates["isFreePreview"] = bool(payload.isFreePreview)
    if "publishAt" in payload.model_fields_set:
        updates["publishAt"] = _as_utc(payload.publishAt)

    await db.chapters.update_one({"_id": ch["_id"]}, {"$set": updates})
    saved = await db.chapters.find_one({"_id": ch["_id"]})
    return _serialize_chapter(saved, book, is_owner=True, unlocked=True, include_content=True)


@router.delete("/{book_id}/chapters/{chapter_id}")
async def delete_chapter(
    book_id: str,
    chapter_id: str,
    current_user: dict = Depends(get_current_user),
):
    book = await _find_book(book_id)
    if book["owner_id"] != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="Only the author can delete chapters.")
    if not ObjectId.is_valid(chapter_id):
        raise HTTPException(status_code=400, detail="Invalid chapter ID")
    res = await db.chapters.delete_one({"_id": ObjectId(chapter_id), "book_id": str(book["_id"])})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Chapter not found")
    return {"message": "Chapter deleted"}


@router.post("/{book_id}/unlock")
async def unlock_book(book_id: str, current_user: dict = Depends(get_current_user)):
    """
    Unlock a paid book for the authenticated reader.
    Records 15% platform fee and 85% author earnings (ready to attach Stripe/Razorpay).
    """
    book = await _find_book(book_id)
    bid = str(book["_id"])
    uid = str(current_user["_id"])

    if book["owner_id"] == uid or book.get("pricing") == "free":
        return {"unlocked": True, "alreadyUnlocked": True, "platformFeeRate": PLATFORM_FEE_RATE}

    existing = await db.book_purchases.find_one({"book_id": bid, "user_id": uid})
    if existing:
        return {"unlocked": True, "alreadyUnlocked": True, "platformFeeRate": PLATFORM_FEE_RATE}

    gross = round(float(book.get("price", 0.0)), 2)
    fee = round(gross * PLATFORM_FEE_RATE, 2)
    author_net = round(gross - fee, 2)

    try:
        await db.book_purchases.insert_one(
            {
                "_id": ObjectId(),
                "book_id": bid,
                "user_id": uid,
                "author_id": book["owner_id"],
                "grossAmount": gross,
                "platformFee": fee,
                "authorEarnings": author_net,
                "platformFeeRate": PLATFORM_FEE_RATE,
                "createdAt": _now_utc(),
            }
        )
    except DuplicateKeyError:
        return {"unlocked": True, "alreadyUnlocked": True, "platformFeeRate": PLATFORM_FEE_RATE}

    await db.books.update_one(
        {"_id": book["_id"]},
        {
            "$inc": {
                "salesCount": 1,
                "grossRevenue": gross,
                "platformFee": fee,
                "authorEarnings": author_net,
            }
        },
    )
    return {
        "unlocked": True,
        "grossAmount": gross,
        "platformFee": fee,
        "authorEarnings": author_net,
        "platformFeeRate": PLATFORM_FEE_RATE,
    }
