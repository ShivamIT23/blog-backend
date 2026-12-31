from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo import ReturnDocument
from app.database import db
from app.dependencies import get_current_user
from app.schemas import (
    CommentCreate,
    CommentOut,
    PostCreate,
    PostTrackIn,
    PostWithAnalytics,
    PostWithUser,
)
from app.utils import (
    DEFAULT_AVATAR_URL,
    calculate_read_time,
    normalize_username,
    replace_nbsp_in_post,
    sanitize_url,
    slugify,
)

router = APIRouter(prefix="/posts", tags=["Posts"])

categoryDefault = [
    {
        "name": "Business",
        "summary": "Insights into markets, companies, and strategies shaping the global economy.",
        "image": "https://res.cloudinary.com/dlovcfdar/image/upload/v1752399515/business_zzx4wx.jpg",
    },
    {
        "name": "Health",
        "summary": "Tips and information to maintain physical and mental well-being.",
        "image": "https://res.cloudinary.com/dlovcfdar/image/upload/v1752399517/health_f6jysd.jpg",
    },
    {
        "name": "Lifestyle",
        "summary": "Ideas and trends to enhance everyday living and personal style.",
        "image": "https://res.cloudinary.com/dlovcfdar/image/upload/v1752399516/lifestyle_d3ofgl.jpg",
    },
    {
        "name": "Technology",
        "summary": "Updates on innovations, gadgets, and the digital world.",
        "image": "https://res.cloudinary.com/dlovcfdar/image/upload/v1752399518/technology_z3uzsg.jpg",
    },
    {
        "name": "Sports",
        "summary": "News, analysis, and stories from the world of athletics.",
        "image": "https://res.cloudinary.com/dlovcfdar/image/upload/v1753523965/sports_g1v2l6.jpg",
    },
    {
        "name": "Education",
        "summary": "Resources and insights for learning and personal development.",
        "image": "https://res.cloudinary.com/dlovcfdar/image/upload/v1752399516/education_jyfggg.jpg",
    },
    {
        "name": "Food",
        "summary": "Recipes, culinary trends, and everything delicious.",
        "image": "https://res.cloudinary.com/dlovcfdar/image/upload/v1752399518/food1_moanwe.jpg",
    },
    {
        "name": "Entertainment",
        "summary": "Movies, music, TV, and celebrity updates.",
        "image": "https://res.cloudinary.com/dlovcfdar/image/upload/v1753523965/entertainment_tkjypc.jpg",
    },
    {
        "name": "Travel",
        "summary": "Guides and inspiration for exploring new destinations.",
        "image": "https://res.cloudinary.com/dlovcfdar/image/upload/v1752399516/travel_r57pso.jpg",
    },
    {
        "name": "Finance",
        "summary": "Advice and news on money management and investments.",
        "image": "https://res.cloudinary.com/dlovcfdar/image/upload/v1752399516/finance_cvjstx.jpg",
    },
    {
        "name": "Fitness",
        "summary": "Workouts, routines, and tips for a healthier lifestyle.",
        "image": "https://res.cloudinary.com/dlovcfdar/image/upload/v1752399516/fitness_kezxra.jpg",
    },
    {
        "name": "Environment",
        "summary": "Information and actions to protect our planet.",
        "image": "https://res.cloudinary.com/dlovcfdar/image/upload/v1752399516/environment_lvrght.jpg",
    },
    {
        "name": "General",
        "summary": "Miscellaneous topics and general updates.",
        "image": "https://res.cloudinary.com/dlovcfdar/image/upload/v1753523965/general_nzk5kz.jpg",
    },
]

CATEGORY_MAP = {item["name"]: item for item in categoryDefault}


def _today_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


async def _reserve_daily_slot(user: dict) -> str:
    """
    Atomically reserve 1 daily publishing slot for the user.
    Individuals get 1/day; approved organizations get 3/day.
    """
    user_id = str(user["_id"])
    day = _today_key()
    daily_limit = int(user.get("dailyLimit", 1))

    existing = await db.daily_quotas.find_one({"user_id": user_id, "day": day})
    if not existing:
        await db.daily_quotas.update_one(
            {"user_id": user_id, "day": day},
            {"$setOnInsert": {"count": 0}},
            upsert=True,
        )

    updated = await db.daily_quotas.find_one_and_update(
        {"user_id": user_id, "day": day, "count": {"$lt": daily_limit}},
        {"$inc": {"count": 1}},
        return_document=ReturnDocument.AFTER,
    )
    if not updated:
        raise HTTPException(
            status_code=429,
            detail=f"Daily post limit reached ({daily_limit} blog(s) per day). Organizations can apply for 3 blogs/day in their profile.",
        )
    return day


async def _release_daily_slot(user_id: str, day: str) -> None:
    await db.daily_quotas.update_one(
        {"user_id": user_id, "day": day, "count": {"$gt": 0}},
        {"$inc": {"count": -1}},
    )


async def _batch_user_map(owner_ids: list[str]) -> Dict[str, Dict[str, Any]]:
    valid_ids = [ObjectId(oid) for oid in set(owner_ids) if ObjectId.is_valid(oid)]
    user_map: Dict[str, Dict[str, Any]] = {}
    if not valid_ids:
        return user_map
    async for user in db.users.find({"_id": {"$in": valid_ids}}):
        user_map[str(user["_id"])] = {
            "name": user.get("name", "Unknown User"),
            "username": user.get("username", ""),
            "photo": user.get("photo", DEFAULT_AVATAR_URL),
            "websiteUrl": user.get("websiteUrl"),
            "accountType": user.get("accountType", "individual"),
        }
    return user_map


def _format_public_post(post: dict, owner: Dict[str, Any]) -> PostWithUser:
    return PostWithUser(
        id=str(post["_id"]),
        slug=post.get("slug"),
        title=post["title"],
        content=post["content"],
        date=post["date"],
        category=post["category"],
        postType=post.get("postType", "article"),
        mainImage=post.get("mainImage"),
        owner_id=post["owner_id"],
        owner_name=owner.get("name", "Unknown User"),
        owner_username=owner.get("username", ""),
        owner_photo=owner.get("photo", DEFAULT_AVATAR_URL),
        owner_website=owner.get("websiteUrl"),
        owner_account_type=owner.get("accountType", "individual"),
        readTime=post.get("readTime", "1 min read"),
        summary=post.get("summary", ""),
        externalUrl=post.get("externalUrl"),
        canonicalUrl=post.get("canonicalUrl"),
        tags=post.get("tags", []),
        likes=int(post.get("likes", 0)),
        whoLiked=post.get("whoLiked", []),
        dislikes=int(post.get("dislikes", 0)),
        whoDisliked=post.get("whoDisliked", []),
        commentCount=int(post.get("commentCount", 0)),
    )


async def _create_post_internal(post: PostCreate, current_user: dict) -> PostWithUser:
    user_id = str(current_user["_id"])
    day = await _reserve_daily_slot(current_user)

    try:
        post_dict = post.model_dump()
        post_dict = replace_nbsp_in_post(post_dict)
        post_dict["owner_id"] = user_id
        post_dict["likes"] = 0
        post_dict["whoLiked"] = []
        post_dict["dislikes"] = 0
        post_dict["whoDisliked"] = []
        post_dict["commentCount"] = 0
        post_dict["views"] = 0
        post_dict["clicks"] = 0
        post_dict["redirects"] = 0
        post_dict["readTime"] = calculate_read_time(post_dict.get("content", ""))
        post_dict["date"] = datetime.now(timezone.utc)
        post_dict["externalUrl"] = sanitize_url(post_dict.get("externalUrl"))
        post_dict["canonicalUrl"] = sanitize_url(post_dict.get("canonicalUrl"))
        post_dict["mainImage"] = sanitize_url(post_dict.get("mainImage"))
        post_dict["tags"] = [t.strip().lower()[:30] for t in (post_dict.get("tags") or []) if t.strip()][:8]

        cat_default = CATEGORY_MAP.get(post_dict["category"], CATEGORY_MAP["General"])
        if not post_dict.get("mainImage"):
            post_dict["mainImage"] = cat_default["image"]
        if not post_dict.get("summary"):
            post_dict["summary"] = cat_default["summary"]

        oid = ObjectId()
        post_dict["_id"] = oid
        post_dict["slug"] = f"{slugify(post_dict['title'])}-{str(oid)[-6:]}"

        await db.posts.insert_one(post_dict)
        await db.users.update_one({"_id": current_user["_id"]}, {"$inc": {"postCount": 1}})
    except Exception:
        await _release_daily_slot(user_id, day)
        raise

    owner = {
        "name": current_user.get("name", "Unknown User"),
        "username": current_user.get("username", ""),
        "photo": current_user.get("photo", DEFAULT_AVATAR_URL),
        "websiteUrl": current_user.get("websiteUrl"),
        "accountType": current_user.get("accountType", "individual"),
    }
    return _format_public_post(post_dict, owner)


@router.post("/", response_model=PostWithUser)
async def create_post(post: PostCreate, current_user: dict = Depends(get_current_user)):
    return await _create_post_internal(post, current_user)


@router.post("/agent/publish", response_model=PostWithUser)
async def agent_publish_post(post: PostCreate, current_user: dict = Depends(get_current_user)):
    """
    Endpoint for OpenBot / AI agents authenticated via X-API-Key (or Bearer JWT).
    Respects the account's daily blog quota (1/day individual, 3/day approved org).
    """
    return await _create_post_internal(post, current_user)


@router.get("/count")
async def get_posts_count(category: Optional[str] = Query(None)):
    query: dict = {}
    if category and category != "All":
        query["category"] = category
    count = await db.posts.count_documents(query)
    return {"count": count, "total": count}


@router.get("/", response_model=List[PostWithUser])
async def get_all_posts(
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
    category: Optional[str] = Query(None),
    postType: Optional[str] = Query(None, pattern="^(all|article|daily|newsletter)$"),
    search: Optional[str] = Query(None),
    username: Optional[str] = Query(None),
    sort: str = Query("latest", pattern="^(latest|top)$"),
):
    query: dict = {}
    if category and category != "All":
        query["category"] = category
    if postType and postType != "all":
        if postType == "article":
            query["$or"] = [{"postType": "article"}, {"postType": {"$exists": False}}]
        else:
            query["postType"] = postType
    if username:
        user = await db.users.find_one({"username": normalize_username(username)})
        if not user:
            return []
        query["owner_id"] = str(user["_id"])
    if search and search.strip():
        escaped = re.escape(search.strip())
        search_or = [
            {"title": {"$regex": escaped, "$options": "i"}},
            {"summary": {"$regex": escaped, "$options": "i"}},
            {"category": {"$regex": escaped, "$options": "i"}},
            {"tags": {"$regex": escaped, "$options": "i"}},
        ]
        if "$or" in query:
            query = {"$and": [query, {"$or": search_or}]}
        else:
            query["$or"] = search_or

    if sort == "top":
        # Score posts server-side by likes + private views without exposing raw view counts
        candidates = await db.posts.find(query).sort([("likes", -1), ("date", -1)]).limit(200).to_list(length=200)
        def _score(p: dict) -> tuple:
            engagement = int(p.get("likes", 0)) * 3 + int(p.get("views", 0)) * 0.2
            dt = p.get("date")
            ts = dt.timestamp() if hasattr(dt, "timestamp") else 0
            return (engagement, ts)
        candidates.sort(key=_score, reverse=True)
        raw_posts = candidates[skip : skip + limit]
    else:
        raw_posts = await db.posts.find(query).sort("date", -1).skip(skip).limit(limit).to_list(length=limit)

    user_map = await _batch_user_map([p["owner_id"] for p in raw_posts])
    default_owner = {"name": "Unknown User", "username": "", "photo": DEFAULT_AVATAR_URL, "websiteUrl": None, "accountType": "individual"}

    return [_format_public_post(p, user_map.get(p["owner_id"], default_owner)) for p in raw_posts]


@router.get("/mine", response_model=List[PostWithAnalytics])
async def get_my_posts(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
):
    user_id = str(current_user["_id"])
    owner = {
        "name": current_user.get("name", "Unknown User"),
        "username": current_user.get("username", ""),
        "photo": current_user.get("photo", DEFAULT_AVATAR_URL),
        "websiteUrl": current_user.get("websiteUrl"),
        "accountType": current_user.get("accountType", "individual"),
    }
    posts: List[PostWithAnalytics] = []
    async for post in db.posts.find({"owner_id": user_id}).sort("date", -1).skip(skip).limit(limit):
        base = _format_public_post(post, owner)
        posts.append(
            PostWithAnalytics(
                **base.model_dump(),
                views=int(post.get("views", 0)),
                clicks=int(post.get("clicks", 0)),
                redirects=int(post.get("redirects", 0)),
            )
        )
    return posts


async def _find_post_by_id_or_slug(post_id: str) -> dict:
    post = None
    if ObjectId.is_valid(post_id):
        post = await db.posts.find_one({"_id": ObjectId(post_id)})
    if not post:
        post = await db.posts.find_one({"slug": post_id})
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    return post


@router.get("/{post_id}", response_model=PostWithUser)
async def get_one_post(post_id: str):
    post = await _find_post_by_id_or_slug(post_id)
    user_map = await _batch_user_map([post["owner_id"]])
    default_owner = {"name": "Unknown User", "username": "", "photo": DEFAULT_AVATAR_URL, "websiteUrl": None, "accountType": "individual"}
    return _format_public_post(post, user_map.get(post["owner_id"], default_owner))


@router.post("/{post_id}/track")
async def track_post_event(post_id: str, payload: PostTrackIn):
    """Increment private owner-only analytics counter for a post."""
    post = await _find_post_by_id_or_slug(post_id)
    field_map = {"view": "views", "click": "clicks", "redirect": "redirects"}
    field = field_map[payload.event]
    await db.posts.update_one({"_id": post["_id"]}, {"$inc": {field: 1}})
    return {"ok": True}


@router.put("/{post_id}", response_model=PostWithUser)
async def update_post(
    post_id: str,
    updated_post: PostCreate,
    current_user: dict = Depends(get_current_user),
):
    if not ObjectId.is_valid(post_id):
        raise HTTPException(status_code=400, detail="Invalid post ID format")

    post = await db.posts.find_one({"_id": ObjectId(post_id)})
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    if post["owner_id"] != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="You are not the owner of this post")

    update_data = replace_nbsp_in_post(updated_post.model_dump())
    update_data["readTime"] = calculate_read_time(update_data.get("content", ""))
    update_data["externalUrl"] = sanitize_url(update_data.get("externalUrl"))
    update_data["canonicalUrl"] = sanitize_url(update_data.get("canonicalUrl"))
    update_data["mainImage"] = sanitize_url(update_data.get("mainImage")) or post.get("mainImage")
    update_data["tags"] = [t.strip().lower()[:30] for t in (update_data.get("tags") or []) if t.strip()][:8]

    await db.posts.update_one({"_id": ObjectId(post_id)}, {"$set": update_data})
    saved = await db.posts.find_one({"_id": ObjectId(post_id)})
    owner = {
        "name": current_user.get("name", "Unknown User"),
        "username": current_user.get("username", ""),
        "photo": current_user.get("photo", DEFAULT_AVATAR_URL),
        "websiteUrl": current_user.get("websiteUrl"),
        "accountType": current_user.get("accountType", "individual"),
    }
    return _format_public_post(saved, owner)


@router.delete("/{post_id}")
async def delete_post(post_id: str, current_user: dict = Depends(get_current_user)):
    if not ObjectId.is_valid(post_id):
        raise HTTPException(status_code=400, detail="Invalid post ID format")

    post = await db.posts.find_one({"_id": ObjectId(post_id)})
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    if post["owner_id"] != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="You can't delete this post")

    await db.posts.delete_one({"_id": ObjectId(post_id)})
    await db.users.update_one(
        {"_id": current_user["_id"], "postCount": {"$gt": 0}},
        {"$inc": {"postCount": -1}},
    )
    return {"message": "Post deleted successfully"}


@router.post("/{post_id}/like")
async def like_post(post_id: str, current_user: dict = Depends(get_current_user)):
    """Atomic like/unlike toggle; removes existing dislike if present."""
    if not ObjectId.is_valid(post_id):
        raise HTTPException(status_code=400, detail="Invalid post ID format")

    oid = ObjectId(post_id)
    user_id = str(current_user["_id"])
    post = await db.posts.find_one({"_id": oid})
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    if user_id in (post.get("whoLiked") or []):
        updated = await db.posts.find_one_and_update(
            {"_id": oid, "whoLiked": user_id},
            {"$pull": {"whoLiked": user_id}, "$inc": {"likes": -1}},
            return_document=ReturnDocument.AFTER,
        )
        user_liked = False
        user_disliked = user_id in ((updated or post).get("whoDisliked") or [])
    else:
        inc: dict = {"likes": 1}
        update_doc: dict = {"$addToSet": {"whoLiked": user_id}, "$inc": inc}
        if user_id in (post.get("whoDisliked") or []):
            update_doc["$pull"] = {"whoDisliked": user_id}
            inc["dislikes"] = -1
        updated = await db.posts.find_one_and_update(
            {"_id": oid, "whoLiked": {"$ne": user_id}},
            update_doc,
            return_document=ReturnDocument.AFTER,
        )
        user_liked = True
        user_disliked = False

    doc = updated or post
    return {
        "message": "Post liked" if user_liked else "Like removed",
        "likes": max(0, int(doc.get("likes", 0))),
        "dislikes": max(0, int(doc.get("dislikes", 0))),
        "whoLiked": doc.get("whoLiked", []),
        "whoDisliked": doc.get("whoDisliked", []),
        "userLiked": user_liked,
        "userDisliked": user_disliked,
    }


@router.post("/{post_id}/dislike")
async def dislike_post(post_id: str, current_user: dict = Depends(get_current_user)):
    """Atomic dislike toggle; removes existing like if present."""
    if not ObjectId.is_valid(post_id):
        raise HTTPException(status_code=400, detail="Invalid post ID format")

    oid = ObjectId(post_id)
    user_id = str(current_user["_id"])
    post = await db.posts.find_one({"_id": oid})
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    if user_id in (post.get("whoDisliked") or []):
        updated = await db.posts.find_one_and_update(
            {"_id": oid, "whoDisliked": user_id},
            {"$pull": {"whoDisliked": user_id}, "$inc": {"dislikes": -1}},
            return_document=ReturnDocument.AFTER,
        )
        user_disliked = False
        user_liked = user_id in ((updated or post).get("whoLiked") or [])
    else:
        inc: dict = {"dislikes": 1}
        update_doc: dict = {"$addToSet": {"whoDisliked": user_id}, "$inc": inc}
        if user_id in (post.get("whoLiked") or []):
            update_doc["$pull"] = {"whoLiked": user_id}
            inc["likes"] = -1
        updated = await db.posts.find_one_and_update(
            {"_id": oid, "whoDisliked": {"$ne": user_id}},
            update_doc,
            return_document=ReturnDocument.AFTER,
        )
        user_disliked = True
        user_liked = False

    doc = updated or post
    return {
        "message": "Post disliked" if user_disliked else "Dislike removed",
        "likes": max(0, int(doc.get("likes", 0))),
        "dislikes": max(0, int(doc.get("dislikes", 0))),
        "whoLiked": doc.get("whoLiked", []),
        "whoDisliked": doc.get("whoDisliked", []),
        "userLiked": user_liked,
        "userDisliked": user_disliked,
    }


@router.get("/{post_id}/comments", response_model=List[CommentOut])
async def get_post_comments(post_id: str):
    post = await _find_post_by_id_or_slug(post_id)
    pid = str(post["_id"])
    raw_comments = await db.comments.find({"post_id": pid}).sort("date", -1).to_list(length=200)
    user_map = await _batch_user_map([c["owner_id"] for c in raw_comments])
    default_owner = {"name": "Unknown User", "username": "", "photo": DEFAULT_AVATAR_URL}

    result: List[CommentOut] = []
    for c in raw_comments:
        owner = user_map.get(c["owner_id"], default_owner)
        result.append(
            CommentOut(
                id=str(c["_id"]),
                post_id=pid,
                owner_id=c["owner_id"],
                owner_name=owner.get("name", "Unknown User"),
                owner_username=owner.get("username", ""),
                owner_photo=owner.get("photo", DEFAULT_AVATAR_URL),
                text=c["text"],
                date=c["date"],
            )
        )
    return result


@router.post("/{post_id}/comments", response_model=CommentOut)
async def create_post_comment(
    post_id: str,
    payload: CommentCreate,
    current_user: dict = Depends(get_current_user),
):
    post = await _find_post_by_id_or_slug(post_id)
    pid = str(post["_id"])
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Comment cannot be empty")

    comment_doc = {
        "_id": ObjectId(),
        "post_id": pid,
        "owner_id": str(current_user["_id"]),
        "text": text,
        "date": datetime.now(timezone.utc),
    }
    await db.comments.insert_one(comment_doc)
    await db.posts.update_one({"_id": post["_id"]}, {"$inc": {"commentCount": 1}})

    return CommentOut(
        id=str(comment_doc["_id"]),
        post_id=pid,
        owner_id=comment_doc["owner_id"],
        owner_name=current_user.get("name", "Unknown User"),
        owner_username=current_user.get("username", ""),
        owner_photo=current_user.get("photo", DEFAULT_AVATAR_URL),
        text=comment_doc["text"],
        date=comment_doc["date"],
    )


@router.delete("/{post_id}/comments/{comment_id}")
async def delete_post_comment(
    post_id: str,
    comment_id: str,
    current_user: dict = Depends(get_current_user),
):
    if not ObjectId.is_valid(comment_id):
        raise HTTPException(status_code=400, detail="Invalid comment ID")

    post = await _find_post_by_id_or_slug(post_id)
    comment = await db.comments.find_one({"_id": ObjectId(comment_id), "post_id": str(post["_id"])})
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")

    user_id = str(current_user["_id"])
    if comment["owner_id"] != user_id and post["owner_id"] != user_id:
        raise HTTPException(status_code=403, detail="You cannot delete this comment")

    await db.comments.delete_one({"_id": ObjectId(comment_id)})
    await db.posts.update_one(
        {"_id": post["_id"], "commentCount": {"$gt": 0}},
        {"$inc": {"commentCount": -1}},
    )
    return {"message": "Comment deleted"}
