# PaidPen Blog Backend v2.0

FastAPI backend for **PaidPen** (by **OpnixLabs**) — powering user authentication, subdomains & custom domains, public author portfolios, blogs & serialized paid books, AdSense monetization & plans, private analytics, organization publishing quotas, newsletter subscribers, and automated AI agent publishing via REST API or MCP.

- **Production API**: https://paidpen-api.shivam-gupta.in
- **Frontend**: https://paidpen.shivam-gupta.in
- **Admin Portal**: https://paidpen-admin.shivam-gupta.in

## Features

- **Authentication & API Keys**: JWT auth (`python-jose` + `bcrypt`) and per-user revocable API keys (`X-API-Key`).
- **Blogs, Comments & Reactions**: Full CRUD for posts with slug URLs, read time calculation, categories, likes/dislikes, and comments.
- **Books & Chapters (Free / Paid)**: Serialized book publishing with free preview chapters, scheduled `publishAt` chapters, paid unlocks (15% platform fee / 85% author earnings), and author earnings summaries.
- **Subdomains, Custom Domains & AdSense**: Availability checks, TLS verification hook (`check-subdomain-tls`), custom domain requests, and 1-click Google AdSense applications with admin review.
- **Public Portfolios & SEO**: `/users/by-username/{username}` and `/users/by-subdomain/{subdomain}` endpoints (never expose `email` or private analytics), `/ecosystem`, `/robots.txt`, and dynamic `/sitemap.xml` covering pages, users, posts, and books.
- **Private Owner Analytics**: Tracks post `views`, `clicks`, and external website `redirects` — returned only to the owner.
- **Atomic Daily Quotas**: Enforced in MongoDB (`daily_quotas`): **1 post/day** for individuals, **3 posts/day** for admin-approved organizations.
- **Plans & Subscribers**: Admin-managed pricing plans (`/plans`, auto-seeded with Individual and Organization & Pro Domain defaults) and topic-based newsletter subscriptions (`/subscribers`).
- **AI Agent / MCP Publishing**: Publish programmatically via `POST /posts/agent/publish` or using the included stdio MCP server (`mcp_server.py`).
- **Media & Notifications**: Cloudinary image uploads (5 MB max; JPEG/PNG/WebP/GIF) and email notifications via Resend (with SMTP fallback).

## Tech Stack

- **Framework**: FastAPI
- **Database**: Azure DocumentDB (MongoDB API) / MongoDB with Motor (async driver)
- **Auth**: JWT (`python-jose[cryptography]`), `passlib[bcrypt]`
- **Uploads**: Cloudinary
- **Email**: Resend API / SMTP
- **Validation**: Pydantic
- **Testing**: pytest, httpx

## Environment Variables

Create a `.env` file at the project root:

```env
# Azure DocumentDB (MongoDB-compatible) — preferred
# If MONGO_CLUSTER_NAME is set, the SRV connection string is built automatically.
MONGO_CLUSTER_NAME=
MONGO_HOST=
MONGO_USER=
MONGO_PASSWORD=

# Or use a direct MongoDB URI instead of MONGO_CLUSTER_NAME
MONGO_URI=mongodb://localhost:27017
DB_NAME=blog

JWT_SECRET=replace-with-strong-random-secret
SITE_URL=https://paidpen.shivam-gupta.in
ALLOWED_ORIGINS=http://localhost:4200,http://localhost:4201,https://paidpen.shivam-gupta.in,https://paidpen-admin.shivam-gupta.in,https://admin.paidpen.shivam-gupta.in,https://opnixlabs.com,https://opnixlabs.in,https://noappmusic.online,https://analyzer.shivam-gupta.in
ADMIN_EMAIL=admin@opnixlabs.com

# Email (uses Resend if RESEND_API_KEY is set, otherwise SMTP)
RESEND_API_KEY=
RESEND_FROM=PaidPen <onboarding@resend.dev>
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=

# Cloudinary
CLOUDINARY_CLOUD_NAME=
CLOUDINARY_API_KEY=
CLOUDINARY_API_SECRET=
```

## API Overview

| Router | Prefix | Highlights |
| --- | --- | --- |
| Health & SEO | `/` | `GET /`, `GET /ecosystem`, `GET /robots.txt`, `GET /sitemap.xml` |
| Users & Auth | `/users` | Register, login, profile (`/me`), photo upload, domains, AdSense & org applications, API keys, private analytics, admin review, public username/subdomain profiles |
| Posts | `/posts` | List/count/search, CRUD, `/agent/publish`, `/mine`, `/{post_id}/track`, likes/dislikes, comments |
| Books | `/books` | List/search, CRUD, `/mine`, `/mine/earnings`, chapters CRUD with preview & scheduling, `/{book_id}/unlock` |
| Plans | `/plans` | Public list of active plans, admin CRUD |
| Subscribers | `/subscribers` | Public subscribe by topic, admin list |

Interactive API docs are available locally at:
- Swagger UI: `http://localhost:5000/docs`
- ReDoc: `http://localhost:5000/redoc`

## Local Setup

```bash
git clone https://github.com/ShivamIT23/blog-backend.git
cd blog-backend
python -m venv venv
# Windows: venv\Scripts\activate
# macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:api --reload --port 5000
```

### Seed Sample Blogs (Optional)

Insert 5 demo authors and 50 sample blog posts into the configured database:

```bash
python seed_blogs.py
```

### Run Tests

```bash
pytest
```

## Docker Deployment

Note the filename casing: `DockerFile`.

```bash
docker build -f DockerFile -t blog-backend:v2 .
docker run -d \
  --name blog-backend \
  --restart unless-stopped \
  -p 127.0.0.1:5000:5000 \
  --env-file .env \
  blog-backend:v2
```

In production, a reverse proxy (e.g. Caddy) forwards `https://paidpen-api.shivam-gupta.in` to `127.0.0.1:5000`.

## Agent / MCP Publishing

1. Sign in at https://paidpen.shivam-gupta.in and open `/dashboard`.
2. Click **Generate key**.
3. Either call the REST endpoint directly:
   - `POST /posts/agent/publish` with header `X-API-Key: <your-key>`
4. Or run `mcp_server.py` as a stdio MCP server with:
   - `SOULSCRIPT_API_URL=https://paidpen-api.shivam-gupta.in`
   - `SOULSCRIPT_API_KEY=<your-key>`

Available MCP tools: `publish_blog`, `check_daily_quota`, `list_my_blogs`, `get_my_analytics`.

## License

MIT — see [LICENSE](LICENSE).
