import os

os.environ.setdefault("JWT_SECRET", "test-secret-for-pytest-only-do-not-use-in-prod")
os.environ.setdefault("ADMIN_EMAIL", "admin@opnixlabs.com")

from fastapi.testclient import TestClient
from app.main import api
from app.utils import (
    ECOSYSTEM_SEO_ONLY_LINKS,
    ECOSYSTEM_UI_LINKS,
    calculate_read_time,
    is_valid_username,
    sanitize_url,
    slugify,
)

client = TestClient(api)


def test_utils_sanitize_url_blocks_javascript():
    assert sanitize_url("javascript:alert(1)") is None
    assert sanitize_url("data:text/html,<script>alert(1)</script>") is None
    assert sanitize_url("https://opnixlabs.com") == "https://opnixlabs.com"
    assert sanitize_url("http://example.com/blog") == "http://example.com/blog"


def test_utils_username_validation():
    assert is_valid_username("opnixlabs") is True
    assert is_valid_username("shivam_23") is True
    assert is_valid_username("ab") is False
    assert is_valid_username("Bad Name!") is False


def test_utils_read_time_and_slugify():
    assert calculate_read_time("<p>" + "word " * 450 + "</p>") == "3 min read"
    assert slugify("<h1>Hello World!</h1>") == "hello-world"


def test_invalid_object_id_returns_400_not_500():
    resp = client.get("/users/not-a-valid-id")
    assert resp.status_code == 400


def test_ecosystem_separates_ui_and_seo_only_links():
    resp = client.get("/ecosystem")
    assert resp.status_code == 200
    data = resp.json()
    ui_urls = {item["url"] for item in data["uiLinks"]}
    assert "https://opnixlabs.com" in ui_urls
    assert "https://opnixlabs.in" in ui_urls
    assert "https://noappmusic.online" in ui_urls
    assert "https://analyzer.shivam-gupta.in" in ui_urls
    # Non-UI SEO-only links must NOT appear in uiLinks
    for seo_url in ECOSYSTEM_SEO_ONLY_LINKS:
        assert seo_url not in ui_urls
        assert seo_url in data["sameAs"]


def test_sitemap_includes_all_ecosystem_links():
    resp = client.get("/sitemap.xml")
    assert resp.status_code == 200
    body = resp.text
    for item in ECOSYSTEM_UI_LINKS:
        assert item["url"] in body
    for seo_url in ECOSYSTEM_SEO_ONLY_LINKS:
        assert seo_url in body


def test_protected_endpoints_require_auth():
    assert client.get("/users/me").status_code == 401
    assert client.get("/users/me/analytics").status_code == 401
    assert client.post("/posts/agent/publish", json={"title": "x", "category": "General", "content": "y"}).status_code == 401


def test_build_mongo_uri_azure_documentdb(monkeypatch):
    from app.database import build_mongo_uri

    monkeypatch.setenv("MONGO_CLUSTER_NAME", "docdb-cluster-20261228-1150")
    monkeypatch.setenv("MONGO_USER", "adminuser")
    monkeypatch.setenv("MONGO_PASSWORD", "p@ss:word/1")
    monkeypatch.delenv("MONGO_HOST", raising=False)

    uri = build_mongo_uri()
    assert uri.startswith("mongodb+srv://adminuser:p%40ss%3Aword%2F1@docdb-cluster-20261228-1150.mongocluster.cosmos.azure.com/")
    assert "authMechanism=SCRAM-SHA-256" in uri
    assert "tls=true" in uri
