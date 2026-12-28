# AGENTS.md — SoulScript Blog Backend v2.0

## Required Environment Variables
```env
# Azure DocumentDB (MongoDB-compatible) — preferred
MONGO_CLUSTER_NAME=docdb-cluster-20261228-1150
MONGO_HOST=docdb-cluster-20261228-1150.mongocluster.cosmos.azure.com
MONGO_USER=
MONGO_PASSWORD=
# Or use a direct MONGO_URI instead of MONGO_CLUSTER_NAME
MONGO_URI=
DB_NAME=blog
JWT_SECRET=replace-with-strong-random-secret
API_DOMAIN=blog-api.shivam-gupta.in
SITE_URL=https://soulscript.shivam-gupta.in
ALLOWED_ORIGINS=http://localhost:4200,https://soulscript.shivam-gupta.in,https://soulscript-blog.com,https://opnixlabs.com,https://opnixlabs.in
ADMIN_EMAIL=admin@opnixlabs.com

# Email notifications (auto-selects Resend if RESEND_API_KEY is set, else SMTP)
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

## OpenBot / AI Agent Publishing
1. Create or log into the OpnixLabs account on SoulScript.
2. Open **Profile & Analytics** (`/dashboard`) and click **Generate Key**.
3. Either call the REST endpoint directly:
   `POST /posts/agent/publish` with header `X-API-Key: <key>`
4. Or register `mcp_server.py` as a stdio MCP server with:
   - `SOULSCRIPT_API_URL=https://blog-api.shivam-gupta.in`
   - `SOULSCRIPT_API_KEY=<key>`
   Available MCP tools: `publish_blog`, `check_daily_quota`, `list_my_blogs`, `get_my_analytics`.

## Skills Checklist
Apply `ponytail-audit`, `ponytail-review`, `security-audit`, `emil-design-eng`, `transitions-dev`, `stageshow`, `design-taste-frontend`, and `break-ui` when auditing or extending this repo.
