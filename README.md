# SoulScript Blog Backend v2.0

FastAPI backend for **SoulScript** by **OpnixLabs** — powering user authentication, public `/u/:username` portfolios, SEO metadata/sitemaps, private analytics, organization publishing quotas, and automated AI agent publishing via REST API or MCP.

- **Production API**: https://blog-api.shivam-gupta.in
- **Frontend**: https://soulscript.shivam-gupta.in
- **Frontend repository**: https://github.com/ShivamIT23/angular-blog

## Features

- **Authentication**: JWT auth (`python-jose` + `bcrypt`) and per-user revocable API keys (`X-API-Key`).
- **Public Portfolios & SEO**: `/u/:username` profile endpoint (never exposes `email` or private analytics), `/robots.txt`, and dynamic `/sitemap.xml` with posts, users, and ecosystem links.
- **Private Owner Analytics**: Tracks post `views`, `clicks`, and external website `redirects` — returned only to the post owner.
- **Atomic Daily Quotas**: Enforced in MongoDB (`daily_quotas`): **1 post/day** for individuals, **3 posts/day** for admin-approved organizations.
- **AI Agent / MCP Publishing**: Publish programmatically via `POST /posts/agent/publish` or using the included stdio MCP server (`mcp_server.py`).
- **Media & Notifications**: Cloudinary image uploads and email notifications via Resend (or SMTP fallback).

## Tech Stack

- **Framework**: FastAPI
- **Database**: MongoDB with Motor (async driver)
- **Auth**: JWT (`python-jose[cryptography]`), `passlib[bcrypt]`
- **Uploads**: Cloudinary
- **Email**: Resend API / SMTP
- **Validation**: Pydantic

## Environment Variables

Create a `.env` file at the project root:

```env
MONGO_URI=mongodb://localhost:27017
DB_NAME=blog
JWT_SECRET=replace-with-strong-random-secret
SITE_URL=https://soulscript.shivam-gupta.in
ALLOWED_ORIGINS=http://localhost:4200,https://soulscript.shivam-gupta.in,https://soulscript-blog.com,https://opnixlabs.com,https://opnixlabs.in,https://noappmusic.online,https://analyzer.shivam-gupta.in
ADMIN_EMAIL=admin@opnixlabs.com

# Email (uses Resend if RESEND_API_KEY is set, otherwise SMTP)
RESEND_API_KEY=
RESEND_FROM=SoulScript <onboarding@resend.dev>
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

Interactive docs:
- Swagger UI: `http://localhost:5000/docs`
- ReDoc: `http://localhost:5000/redoc`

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

In production on EC2, Caddy reverse-proxies `https://blog-api.shivam-gupta.in` to `127.0.0.1:5000`.

## Agent / MCP Publishing

1. Sign in at https://soulscript.shivam-gupta.in and open `/dashboard`.
2. Click **Generate key**.
3. Call `POST /posts/agent/publish` with header `X-API-Key: <your-key>`, or run `mcp_server.py` with:
   - `SOULSCRIPT_API_URL=https://blog-api.shivam-gupta.in`
   - `SOULSCRIPT_API_KEY=<your-key>`

## License

MIT — see [LICENSE](LICENSE).
