import html
import math
import re
from urllib.parse import urlparse
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

DEFAULT_AVATAR_URL = (
    "https://res.cloudinary.com/dlovcfdar/image/upload/w_100/v1752399063/p3img_r9qqsr.jpg"
)

# Public links shown in the UI ecosystem bar/footer
ECOSYSTEM_UI_LINKS = [
    {"name": "OpnixLabs", "url": "https://opnixlabs.com", "label": "opnixlabs.com"},
    {"name": "OpnixLabs India", "url": "https://opnixlabs.in", "label": "opnixlabs.in"},
    {"name": "NoAppMusic", "url": "https://noappmusic.online", "label": "noappmusic.online"},
    {"name": "Analyzer", "url": "https://analyzer.shivam-gupta.in", "label": "analyzer.shivam-gupta.in"},
]

# Non-UI SEO-only links (sitemap & structured data sameAs only)
ECOSYSTEM_SEO_ONLY_LINKS = [
    "https://live-conferrence.shivam-gupta.in",
    "https://truehook.opnixlabs.com",
]

USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{2,29}$")
SUBDOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,28}[a-z0-9])?$")
DOMAIN_RE = re.compile(
    r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$"
)
RESERVED_SUBDOMAINS = {
    "www", "api", "admin", "app", "mail", "smtp", "ftp", "blog",
    "blogs", "docs", "help", "support", "status", "static", "cdn",
    "assets", "auth", "login", "register", "dashboard", "PaidPen",
    "ns1", "ns2", "billing", "pay", "ads", "adsense",
}
TAG_RE = re.compile(r"<[^>]+>")
NON_SLUG_RE = re.compile(r"[^a-z0-9]+")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def strip_html(value: str) -> str:
    if not value:
        return ""
    text = TAG_RE.sub(" ", value)
    return html.unescape(text).strip()


def replace_nbsp_in_post(post: dict) -> dict:
    """Replace all occurrences of '&nbsp;' with a space in title and content."""
    if "title" in post and isinstance(post["title"], str):
        post["title"] = post["title"].replace("&nbsp;", " ")
    if "content" in post and isinstance(post["content"], str):
        post["content"] = post["content"].replace("&nbsp;", " ")
    return post


def calculate_read_time(html_content: str) -> str:
    words = len(strip_html(html_content).split())
    minutes = max(1, math.ceil(words / 200))
    return f"{minutes} min read"


def sanitize_url(url: str | None) -> str | None:
    """Allow only http/https URLs to block javascript: and data: XSS vectors."""
    if not url:
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    return cleaned


def normalize_username(raw: str) -> str:
    return raw.strip().lower().lstrip("@")


def is_valid_username(username: str) -> bool:
    return bool(USERNAME_RE.match(username))


def normalize_subdomain(raw: str) -> str:
    cleaned = raw.strip().lower()
    cleaned = re.sub(r"^https?://", "", cleaned)
    if cleaned.endswith(".paidpen.shivam-gupta.in"):
        cleaned = cleaned[: -len(".paidpen.shivam-gupta.in")]
    return cleaned.strip(".")


def is_valid_subdomain(subdomain: str) -> bool:
    return bool(SUBDOMAIN_RE.match(subdomain)) and subdomain not in RESERVED_SUBDOMAINS


def normalize_custom_domain(raw: str) -> str:
    cleaned = raw.strip().lower()
    cleaned = re.sub(r"^https?://", "", cleaned)
    return cleaned.split("/")[0].strip(".")


def is_valid_custom_domain(domain: str) -> bool:
    return bool(DOMAIN_RE.match(domain))


def slugify(text: str) -> str:
    plain = strip_html(text).lower()
    slug = NON_SLUG_RE.sub("-", plain).strip("-")
    return slug[:70] or "post"
