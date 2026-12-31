from datetime import datetime, timezone
import os
from bson import ObjectId
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.security import OAuth2PasswordRequestForm
from pymongo.errors import DuplicateKeyError
from app.auth import create_access_token, generate_api_key
from app.cloudinary_utils import cloudinary
from app.database import db
from app.dependencies import get_admin_user, get_current_user
from app.email_utils import notify_admin_company_application
from app.schemas import (
    AdminReviewIn,
    AdSenseReviewIn,
    AnalyticsSummary,
    ApiKeyOut,
    CompanyApplicationIn,
    DomainUpdateIn,
    PhotoChangeOut,
    PostAnalyticsRow,
    PostWithUser,
    PublicUserProfile,
    Token,
    UserCreate,
    UserInfo,
    UserOut,
    UserUpdate,
)
from app.utils import (
    DEFAULT_AVATAR_URL,
    is_valid_custom_domain,
    is_valid_subdomain,
    is_valid_username,
    normalize_custom_domain,
    normalize_subdomain,
    normalize_username,
    sanitize_url,
)

router = APIRouter(prefix="/users", tags=["Users", "Authentication"])

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB


def _today_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _current_month_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def _is_admin_doc(user: dict) -> bool:
    admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    return bool(user.get("isAdmin", False)) or (
        bool(admin_email) and user.get("email", "").lower() == admin_email
    )


async def _get_daily_used(user_id: str) -> int:
    quota = await db.daily_quotas.find_one({"user_id": user_id, "day": _today_key()})
    return int(quota.get("count", 0)) if quota else 0


async def _serialize_user_out(user: dict) -> UserOut:
    user_id = str(user["_id"])
    daily_used = await _get_daily_used(user_id)
    username = user.get("username", "")
    return UserOut(
        id=user_id,
        email=user["email"],
        username=username,
        name=user.get("name", ""),
        photo=user.get("photo", DEFAULT_AVATAR_URL),
        accountType=user.get("accountType", "individual"),
        dailyLimit=int(user.get("dailyLimit", 1)),
        dailyPostsUsed=daily_used,
        dailyApprovalStatus=user.get("dailyApprovalStatus", "none"),
        websiteUrl=user.get("websiteUrl"),
        bio=user.get("bio"),
        companyName=user.get("companyName"),
        isAdmin=_is_admin_doc(user),
        hasApiKey=bool(user.get("api_key_hash")),
        apiKeyPrefix=user.get("api_key_prefix"),
        adsenseStatus=user.get("adsenseStatus", "none"),
        adsenseAppliedAt=user.get("adsenseAppliedAt"),
        adsensePublisherId=user.get("adsensePublisherId"),
        adRpm=float(user.get("adRpm", 2.5)),
        subdomain=user.get("subdomain") or username,
        domainPlan=user.get("domainPlan", "free_subdomain"),
        customDomain=user.get("customDomain"),
        domainStatus=user.get("domainStatus", "active"),
    )


@router.post("/", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(user: UserCreate):
    username = normalize_username(user.username)
    if not is_valid_username(username):
        raise HTTPException(
            status_code=400,
            detail="Username must be 3-30 chars, start with letter/number, and contain only lowercase letters, numbers, '-' or '_'.",
        )

    email = user.email.lower()
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=400, detail="Email already registered")
    if await db.users.find_one({"username": username}):
        raise HTTPException(status_code=400, detail="Username is already taken")

    from app.utils import hash_password

    hashed_pw = hash_password(user.password)
    is_org = user.accountType == "organization"
    safe_website = sanitize_url(user.websiteUrl)
    safe_photo = sanitize_url(user.photo) or DEFAULT_AVATAR_URL

    # If another user already claimed this name as their subdomain, keep username
    # available and leave subdomain unset so they can pick a unique one later.
    default_subdomain = None
    if is_valid_subdomain(username):
        sub_taken = await db.users.find_one({"subdomain": username})
        if not sub_taken:
            default_subdomain = username

    user_doc = {
        "name": user.fullName.strip(),
        "username": username,
        "email": email,
        "password": hashed_pw,
        "postCount": 0,
        "changePerMonth": 0,
        "lastPhotoChangeMonth": _current_month_key(),
        "photo": safe_photo,
        "accountType": user.accountType,
        "dailyLimit": 1,  # Everyone starts at 1/day until admin approves org for 3/day
        "dailyApprovalStatus": "pending" if is_org else "none",
        "websiteUrl": safe_website,
        "bio": (user.bio or "").strip() or None,
        "companyName": (user.companyName or "").strip() or None,
        "applicationNote": (user.applicationNote or "").strip() or None,
        "adsenseStatus": "none",
        "adRpm": 2.5,
        "subdomain": default_subdomain,
        "domainPlan": "free_subdomain",
        "domainStatus": "active",
        "isAdmin": False,
        "createdAt": datetime.now(timezone.utc),
    }

    try:
        result = await db.users.insert_one(user_doc)
    except DuplicateKeyError:
        raise HTTPException(status_code=400, detail="Email or username already registered")

    user_doc["_id"] = result.inserted_id

    if is_org:
        await notify_admin_company_application(
            user_name=user_doc["name"],
            username=username,
            email=email,
            company_name=user_doc["companyName"] or user_doc["name"],
            website_url=safe_website,
            note=user_doc["applicationNote"],
        )

    return await _serialize_user_out(user_doc)


@router.post("/login", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    from app.utils import verify_password

    email = form_data.username.strip().lower()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(form_data.password, user["password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = create_access_token(data={"sub": user["email"]})
    return Token(
        access_token=token,
        token_type="bearer",
        user_photo=user.get("photo", DEFAULT_AVATAR_URL),
        user_id=str(user["_id"]),
        username=user.get("username", ""),
        accountType=user.get("accountType", "individual"),
        dailyLimit=int(user.get("dailyLimit", 1)),
        dailyApprovalStatus=user.get("dailyApprovalStatus", "none"),
        isAdmin=_is_admin_doc(user),
    )


@router.get("/check-availability")
async def check_availability(username: str | None = None, subdomain: str | None = None):
    result: dict = {}
    if username is not None:
        norm_u = normalize_username(username)
        valid_u = is_valid_username(norm_u)
        taken_u = bool(await db.users.find_one({"username": norm_u})) if valid_u else False
        result["username"] = {
            "value": norm_u,
            "valid": valid_u,
            "available": valid_u and not taken_u,
        }
    if subdomain is not None:
        norm_s = normalize_subdomain(subdomain)
        valid_s = is_valid_subdomain(norm_s)
        taken_s = bool(await db.users.find_one({"subdomain": norm_s})) if valid_s else False
        result["subdomain"] = {
            "value": norm_s,
            "valid": valid_s,
            "available": valid_s and not taken_s,
        }
    return result


@router.get("/check-subdomain-tls")
async def check_subdomain_tls(domain: str = ""):
    """
    Caddy on_demand_tls `ask` endpoint.
    Returns 200 only for claimed <name>.paidpen.shivam-gupta.in subdomains
    so Caddy issues Let's Encrypt certificates safely without abuse.
    """
    host = (domain or "").strip().lower().rstrip(".")
    suffix = ".paidpen.shivam-gupta.in"
    if not host.endswith(suffix):
        raise HTTPException(status_code=404, detail="Domain not allowed")

    sub = host[: -len(suffix)]
    if not sub or "." in sub or sub == "www":
        raise HTTPException(status_code=404, detail="Subdomain not allowed")

    norm_s = normalize_subdomain(sub)
    if not is_valid_subdomain(norm_s):
        raise HTTPException(status_code=404, detail="Invalid subdomain")

    exists = await db.users.find_one({"subdomain": norm_s}, {"_id": 1})
    if not exists:
        raise HTTPException(status_code=404, detail="Subdomain not claimed")

    return {"ok": True, "subdomain": norm_s}


@router.get("/me", response_model=UserOut)
async def get_me(current_user: dict = Depends(get_current_user)):
    return await _serialize_user_out(current_user)


@router.put("/me", response_model=UserOut)
async def update_me(payload: UserUpdate, current_user: dict = Depends(get_current_user)):
    updates: dict = {}
    if payload.fullName is not None:
        updates["name"] = payload.fullName.strip()
    if payload.username is not None:
        new_username = normalize_username(payload.username)
        if not is_valid_username(new_username):
            raise HTTPException(
                status_code=400,
                detail="Username must be 3-30 chars, start with letter/number, and contain only lowercase letters, numbers, '-' or '_'.",
            )
        if new_username != current_user.get("username", ""):
            existing = await db.users.find_one(
                {"username": new_username, "_id": {"$ne": current_user["_id"]}}
            )
            if existing:
                raise HTTPException(status_code=400, detail="Username is already taken")
            updates["username"] = new_username
    if payload.bio is not None:
        updates["bio"] = payload.bio.strip() or None
    if payload.websiteUrl is not None:
        updates["websiteUrl"] = sanitize_url(payload.websiteUrl)
    if payload.companyName is not None:
        updates["companyName"] = payload.companyName.strip() or None

    if updates:
        try:
            await db.users.update_one({"_id": current_user["_id"]}, {"$set": updates})
        except DuplicateKeyError:
            raise HTTPException(status_code=400, detail="Username is already taken")
        current_user = await db.users.find_one({"_id": current_user["_id"]})
    return await _serialize_user_out(current_user)


@router.put("/me/domain", response_model=UserOut)
async def update_my_domain(
    payload: DomainUpdateIn,
    current_user: dict = Depends(get_current_user),
):
    updates: dict = {}
    plan = payload.domainPlan or current_user.get("domainPlan", "free_subdomain")

    if payload.subdomain is not None:
        new_sub = normalize_subdomain(payload.subdomain)
        if not is_valid_subdomain(new_sub):
            raise HTTPException(
                status_code=400,
                detail="Subdomain must be 3-30 lowercase letters, numbers, or hyphens and cannot be a reserved name.",
            )
        existing = await db.users.find_one(
            {"subdomain": new_sub, "_id": {"$ne": current_user["_id"]}}
        )
        if existing:
            raise HTTPException(status_code=400, detail="That subdomain is already taken.")
        updates["subdomain"] = new_sub

    if payload.domainPlan is not None:
        updates["domainPlan"] = payload.domainPlan

    if payload.customDomain is not None:
        cleaned_domain = normalize_custom_domain(payload.customDomain)
        if cleaned_domain:
            if not is_valid_custom_domain(cleaned_domain):
                raise HTTPException(
                    status_code=400,
                    detail="Please enter a valid domain name (e.g. myblog.com).",
                )
            updates["customDomain"] = cleaned_domain
            updates["domainStatus"] = (
                "pending_purchase" if plan == "custom_subdomain" else "pending_dns"
            )
        else:
            updates["customDomain"] = None
            updates["domainStatus"] = "active"
    elif plan == "free_subdomain":
        updates["domainStatus"] = "active"

    if updates:
        try:
            await db.users.update_one({"_id": current_user["_id"]}, {"$set": updates})
        except DuplicateKeyError:
            raise HTTPException(status_code=400, detail="That subdomain is already taken.")
        current_user = await db.users.find_one({"_id": current_user["_id"]})
    return await _serialize_user_out(current_user)


@router.post("/me/apply-adsense", response_model=UserOut)
async def apply_adsense(current_user: dict = Depends(get_current_user)):
    """One-click Google AdSense application for the authenticated creator."""
    status_now = current_user.get("adsenseStatus", "none")
    if status_now == "approved":
        raise HTTPException(status_code=400, detail="Your blog is already approved for Google AdSense.")

    updates = {
        "adsenseStatus": "pending",
        "adsenseAppliedAt": datetime.now(timezone.utc),
    }
    await db.users.update_one({"_id": current_user["_id"]}, {"$set": updates})
    updated_user = await db.users.find_one({"_id": current_user["_id"]})
    return await _serialize_user_out(updated_user)


@router.post("/me/apply-organization", response_model=UserOut)
async def apply_organization(
    application: CompanyApplicationIn,
    current_user: dict = Depends(get_current_user),
):
    if current_user.get("dailyApprovalStatus") == "approved":
        raise HTTPException(status_code=400, detail="Organization 3/day quota is already approved")

    safe_website = sanitize_url(application.websiteUrl)
    updates = {
        "accountType": "organization",
        "companyName": application.companyName.strip(),
        "websiteUrl": safe_website or current_user.get("websiteUrl"),
        "applicationNote": (application.note or "").strip() or None,
        "dailyApprovalStatus": "pending",
    }
    await db.users.update_one({"_id": current_user["_id"]}, {"$set": updates})
    updated_user = await db.users.find_one({"_id": current_user["_id"]})

    await notify_admin_company_application(
        user_name=updated_user.get("name", ""),
        username=updated_user.get("username", ""),
        email=updated_user["email"],
        company_name=updated_user.get("companyName") or updated_user.get("name", ""),
        website_url=updated_user.get("websiteUrl"),
        note=updated_user.get("applicationNote"),
    )
    return await _serialize_user_out(updated_user)


@router.post("/me/api-key", response_model=ApiKeyOut)
async def create_or_rotate_api_key(current_user: dict = Depends(get_current_user)):
    plaintext, key_hash, prefix = generate_api_key()
    await db.users.update_one(
        {"_id": current_user["_id"]},
        {"$set": {"api_key_hash": key_hash, "api_key_prefix": prefix}},
    )
    return ApiKeyOut(
        api_key=plaintext,
        prefix=prefix,
        message="Save this API key now — it will not be shown again.",
    )


@router.delete("/me/api-key")
async def revoke_api_key(current_user: dict = Depends(get_current_user)):
    await db.users.update_one(
        {"_id": current_user["_id"]},
        {"$unset": {"api_key_hash": "", "api_key_prefix": ""}},
    )
    return {"message": "API key revoked"}


@router.get("/me/analytics", response_model=AnalyticsSummary)
async def get_my_analytics(current_user: dict = Depends(get_current_user)):
    """Owner-only analytics dashboard: views, clicks, redirects, and likes."""
    user_id = str(current_user["_id"])
    rows: list[PostAnalyticsRow] = []
    total_views = 0
    total_clicks = 0
    total_redirects = 0
    total_likes = 0

    async for post in db.posts.find({"owner_id": user_id}).sort("date", -1):
        views = int(post.get("views", 0))
        clicks = int(post.get("clicks", 0))
        redirects = int(post.get("redirects", 0))
        likes = int(post.get("likes", 0))
        total_views += views
        total_clicks += clicks
        total_redirects += redirects
        total_likes += likes
        rows.append(
            PostAnalyticsRow(
                id=str(post["_id"]),
                title=post.get("title", ""),
                slug=post.get("slug"),
                views=views,
                clicks=clicks,
                redirects=redirects,
                likes=likes,
                date=post["date"],
            )
        )

    daily_used = await _get_daily_used(user_id)
    adsense_status = current_user.get("adsenseStatus", "none")
    ad_rpm = float(current_user.get("adRpm", 2.5))
    estimated_earnings = (
        round((total_views / 1000.0) * ad_rpm, 2)
        if adsense_status == "approved"
        else 0.0
    )
    return AnalyticsSummary(
        totalViews=total_views,
        totalClicks=total_clicks,
        totalRedirects=total_redirects,
        totalLikes=total_likes,
        totalPosts=len(rows),
        dailyPostsUsed=daily_used,
        dailyLimit=int(current_user.get("dailyLimit", 1)),
        adsenseStatus=adsense_status,
        adRpm=ad_rpm,
        estimatedEarnings=estimated_earnings,
        posts=rows,
    )


@router.get("/admin/applications")
async def list_org_applications(admin: dict = Depends(get_admin_user)):
    apps = []
    cursor = db.users.find({"dailyApprovalStatus": {"$in": ["pending", "approved", "rejected"]}}).sort("createdAt", -1)
    async for user in cursor:
        apps.append(
            {
                "id": str(user["_id"]),
                "name": user.get("name", ""),
                "username": user.get("username", ""),
                "email": user.get("email", ""),
                "companyName": user.get("companyName"),
                "websiteUrl": user.get("websiteUrl"),
                "applicationNote": user.get("applicationNote"),
                "status": user.get("dailyApprovalStatus", "none"),
                "dailyLimit": int(user.get("dailyLimit", 1)),
            }
        )
    return apps


@router.post("/admin/applications/{user_id}")
async def review_org_application(
    user_id: str,
    review: AdminReviewIn,
    admin: dict = Depends(get_admin_user),
):
    if not ObjectId.is_valid(user_id):
        raise HTTPException(status_code=400, detail="Invalid user ID format")

    user = await db.users.find_one({"_id": ObjectId(user_id)})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if review.action == "approve":
        updates = {"dailyApprovalStatus": "approved", "dailyLimit": 3, "accountType": "organization"}
    else:
        updates = {"dailyApprovalStatus": "rejected", "dailyLimit": 1}

    await db.users.update_one({"_id": ObjectId(user_id)}, {"$set": updates})
    return {"id": user_id, "status": updates["dailyApprovalStatus"], "dailyLimit": updates["dailyLimit"]}


@router.get("/admin/adsense-applications")
async def list_adsense_applications(admin: dict = Depends(get_admin_user)):
    apps = []
    cursor = db.users.find(
        {"adsenseStatus": {"$in": ["pending", "approved", "rejected"]}}
    ).sort("adsenseAppliedAt", -1)
    async for user in cursor:
        username = user.get("username", "")
        apps.append(
            {
                "id": str(user["_id"]),
                "name": user.get("name", ""),
                "username": username,
                "email": user.get("email", ""),
                "subdomain": user.get("subdomain") or username,
                "customDomain": user.get("customDomain"),
                "postCount": int(user.get("postCount", 0)),
                "status": user.get("adsenseStatus", "none"),
                "adRpm": float(user.get("adRpm", 2.5)),
                "publisherId": user.get("adsensePublisherId"),
                "appliedAt": user.get("adsenseAppliedAt"),
            }
        )
    return apps


@router.post("/admin/adsense-applications/{user_id}")
async def review_adsense_application(
    user_id: str,
    review: AdSenseReviewIn,
    admin: dict = Depends(get_admin_user),
):
    if not ObjectId.is_valid(user_id):
        raise HTTPException(status_code=400, detail="Invalid user ID format")

    user = await db.users.find_one({"_id": ObjectId(user_id)})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    updates: dict = {
        "adsenseStatus": "approved" if review.action == "approve" else "rejected"
    }
    if review.adRpm is not None:
        updates["adRpm"] = review.adRpm
    if review.publisherId is not None:
        updates["adsensePublisherId"] = review.publisherId.strip() or None

    await db.users.update_one({"_id": ObjectId(user_id)}, {"$set": updates})
    return {
        "id": user_id,
        "status": updates["adsenseStatus"],
        "adRpm": updates.get("adRpm", float(user.get("adRpm", 2.5))),
    }


@router.post("/change-photo", response_model=PhotoChangeOut)
async def change_photo(
    photo: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    if photo.content_type not in ALLOWED_IMAGE_TYPES:
        return PhotoChangeOut(result="invalid_file", other=None, success=False)

    contents = await photo.read()
    if len(contents) > MAX_IMAGE_BYTES:
        return PhotoChangeOut(result="invalid_file", other=None, success=False)

    current_month = _current_month_key()
    stored_month = current_user.get("lastPhotoChangeMonth")
    changes = int(current_user.get("changePerMonth", 0)) if stored_month == current_month else 0

    if changes >= 5:
        return PhotoChangeOut(result="limit_reached", other=None, success=False)

    try:
        result = cloudinary.uploader.upload(contents, folder="profilePhoto")
        optimized_url = result["secure_url"].replace("upload/", "upload/w_200/")
        await db.users.update_one(
            {"_id": current_user["_id"]},
            {
                "$set": {
                    "photo": optimized_url,
                    "changePerMonth": changes + 1,
                    "lastPhotoChangeMonth": current_month,
                }
            },
        )
        updated_user = await db.users.find_one({"_id": current_user["_id"]})
        return PhotoChangeOut(
            result="success",
            other=await _serialize_user_out(updated_user),
            success=True,
        )
    except Exception:
        return PhotoChangeOut(result="error", other=None, success=False)


async def _serialize_public_profile(user: dict, fallback_name: str) -> PublicUserProfile:
    user_id = str(user["_id"])
    posts: list[PostWithUser] = []
    async for post in db.posts.find({"owner_id": user_id}).sort("date", -1).limit(50):
        posts.append(
            PostWithUser(
                id=str(post["_id"]),
                slug=post.get("slug"),
                title=post["title"],
                content=post["content"],
                date=post["date"],
                category=post["category"],
                postType=post.get("postType", "article"),
                mainImage=post.get("mainImage"),
                owner_id=user_id,
                owner_name=user.get("name", "Unknown User"),
                owner_username=user.get("username", ""),
                owner_photo=user.get("photo", DEFAULT_AVATAR_URL),
                owner_website=user.get("websiteUrl"),
                owner_account_type=user.get("accountType", "individual"),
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
        )

    return PublicUserProfile(
        id=user_id,
        username=user.get("username", fallback_name),
        name=user.get("name", "Unknown User"),
        photo=user.get("photo", DEFAULT_AVATAR_URL),
        accountType=user.get("accountType", "individual"),
        websiteUrl=user.get("websiteUrl"),
        bio=user.get("bio"),
        companyName=user.get("companyName"),
        subdomain=user.get("subdomain") or "",
        customDomain=user.get("customDomain"),
        postCount=len(posts),
        posts=posts,
    )


@router.get("/by-username/{username}", response_model=PublicUserProfile)
async def get_profile_by_username(username: str):
    """Public portfolio profile by unique username — NO email or private analytics."""
    normalized = normalize_username(username)
    user = await db.users.find_one({"username": normalized})
    if not user:
        raise HTTPException(status_code=404, detail="Profile not found")
    return await _serialize_public_profile(user, normalized)


@router.get("/by-subdomain/{subdomain}", response_model=PublicUserProfile)
async def get_profile_by_subdomain(subdomain: str):
    """Public blog profile resolved strictly by claimed subdomain."""
    normalized = normalize_subdomain(subdomain)
    if not is_valid_subdomain(normalized):
        raise HTTPException(status_code=404, detail="Subdomain not found")
    user = await db.users.find_one({"subdomain": normalized})
    if not user:
        raise HTTPException(status_code=404, detail="Subdomain not found")
    return await _serialize_public_profile(user, normalized)


@router.get("/{user_id}", response_model=UserInfo)
async def get_user_by_id(user_id: str):
    """Returns public user info by user_id — omits email."""
    if not ObjectId.is_valid(user_id):
        raise HTTPException(status_code=400, detail="Invalid user ID format")

    user = await db.users.find_one({"_id": ObjectId(user_id)})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return UserInfo(
        id=str(user["_id"]),
        username=user.get("username", ""),
        name=user.get("name", "Unknown User"),
        photo=user.get("photo", DEFAULT_AVATAR_URL),
        accountType=user.get("accountType", "individual"),
        websiteUrl=user.get("websiteUrl"),
        bio=user.get("bio"),
        companyName=user.get("companyName"),
    )
