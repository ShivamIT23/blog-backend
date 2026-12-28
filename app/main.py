from contextlib import asynccontextmanager
from datetime import datetime, timezone
import os
from dotenv import load_dotenv
from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from app.database import db, ensure_indexes
from app.routes import posts, users
from app.utils import ECOSYSTEM_SEO_ONLY_LINKS, ECOSYSTEM_UI_LINKS

load_dotenv()

SITE_URL = os.getenv("SITE_URL", "https://soulscript.shivam-gupta.in").rstrip("/")
DEFAULT_ORIGINS = [
    "http://localhost:4200",
    "https://soulscript.shivam-gupta.in",
    "https://soulscript-blog.com",
    "https://opnixlabs.com",
    "https://opnixlabs.in",
    "https://noappmusic.online",
    "https://analyzer.shivam-gupta.in",
]
ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv("ALLOWED_ORIGINS", ",".join(DEFAULT_ORIGINS)).split(",")
    if o.strip()
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await ensure_indexes()
    except Exception:
        # Allow app to boot in environments where DB isn't reachable yet (e.g. unit tests)
        pass
    yield


api = FastAPI(title="SoulScript Blog API v2.0", version="2.0.0", lifespan=lifespan)

api.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key"],
)

api.include_router(users.router)
api.include_router(posts.router)


@api.get("/")
async def index():
    try:
        await db.command("ping")
        return {"status": "ok", "version": "2.0.0", "database": "connected"}
    except Exception:
        return {"status": "degraded", "version": "2.0.0", "database": "unreachable"}


@api.get("/ecosystem")
async def ecosystem():
    return {
        "uiLinks": ECOSYSTEM_UI_LINKS,
        "sameAs": [item["url"] for item in ECOSYSTEM_UI_LINKS] + ECOSYSTEM_SEO_ONLY_LINKS,
    }


@api.get("/robots.txt", response_class=Response)
async def robots_txt():
    content = f"""User-agent: *
Allow: /
Sitemap: {SITE_URL}/sitemap.xml
"""
    return Response(content=content, media_type="text/plain")


@api.get("/sitemap.xml", response_class=Response)
async def sitemap_xml():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls = [
        f"{SITE_URL}/",
        f"{SITE_URL}/blogs",
    ]

    # Public UI ecosystem links + non-UI SEO-only links
    urls.extend(item["url"] for item in ECOSYSTEM_UI_LINKS)
    urls.extend(ECOSYSTEM_SEO_ONLY_LINKS)

    try:
        async for user in db.users.find({"username": {"$exists": True, "$ne": ""}}, {"username": 1}):
            urls.append(f"{SITE_URL}/u/{user['username']}")
        async for post in db.posts.find({}, {"_id": 1, "slug": 1}).sort("date", -1).limit(500):
            identifier = post.get("slug") or str(post["_id"])
            urls.append(f"{SITE_URL}/blog/{identifier}")
    except Exception:
        pass

    xml_items = "\n".join(
        f"  <url><loc>{loc}</loc><lastmod>{today}</lastmod><changefreq>daily</changefreq></url>"
        for loc in dict.fromkeys(urls)
    )
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{xml_items}
</urlset>
"""
    return Response(content=xml, media_type="application/xml")
