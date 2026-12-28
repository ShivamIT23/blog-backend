"""
Minimal stdio MCP server for SoulScript v2.0 so OpenBot or any AI agent
can publish daily blogs in the name of OpnixLabs using an API key.

Env vars:
  SOULSCRIPT_API_URL  (default: https://python.acsend.tech)
  SOULSCRIPT_API_KEY  (required: generated in Profile -> Developer API Key)
"""
import json
import os
import sys
import urllib.error
import urllib.request

API_URL = os.getenv("SOULSCRIPT_API_URL", "https://blog-api.shivam-gupta.in").rstrip("/")
API_KEY = os.getenv("SOULSCRIPT_API_KEY", "").strip()


def _request(method: str, path: str, body: dict | None = None) -> dict:
    if not API_KEY:
        raise RuntimeError("SOULSCRIPT_API_KEY environment variable is required")
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        f"{API_URL}{path}",
        data=data,
        method=method,
        headers={
            "Content-Type": "application/json",
            "X-API-Key": API_KEY,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc


TOOLS = [
    {
        "name": "publish_blog",
        "description": "Publish a blog post on SoulScript as the API key owner (e.g. OpnixLabs). Enforces daily quota.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "category": {"type": "string"},
                "content": {"type": "string", "description": "HTML or plain text body"},
                "summary": {"type": "string"},
                "mainImage": {"type": "string"},
                "externalUrl": {"type": "string", "description": "Website backlink for SEO"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title", "category", "content"],
        },
    },
    {
        "name": "check_daily_quota",
        "description": "Check the current account's daily blog limit and how many posts were published today.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "list_my_blogs",
        "description": "List blogs published by this account with private views/clicks/redirects.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_my_analytics",
        "description": "Get total and per-post views, clicks, redirects, and likes for this account.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _handle_call(name: str, args: dict) -> dict:
    if name == "publish_blog":
        return _request("POST", "/posts/agent/publish", args)
    if name == "check_daily_quota":
        me = _request("GET", "/users/me")
        return {
            "username": me.get("username"),
            "dailyPostsUsed": me.get("dailyPostsUsed"),
            "dailyLimit": me.get("dailyLimit"),
            "dailyApprovalStatus": me.get("dailyApprovalStatus"),
        }
    if name == "list_my_blogs":
        return {"posts": _request("GET", "/posts/mine")}
    if name == "get_my_analytics":
        return _request("GET", "/users/me/analytics")
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        msg = json.loads(line)
        req_id = msg.get("id")
        method = msg.get("method")

        if method == "initialize":
            reply = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "soulscript-mcp", "version": "2.0.0"},
                    "capabilities": {"tools": {}},
                },
            }
        elif method == "tools/list":
            reply = {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
        elif method == "tools/call":
            params = msg.get("params") or {}
            try:
                data = _handle_call(params.get("name", ""), params.get("arguments") or {})
                reply = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"content": [{"type": "text", "text": json.dumps(data, indent=2)}]},
                }
            except Exception as exc:
                reply = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "isError": True,
                        "content": [{"type": "text", "text": str(exc)}],
                    },
                }
        elif req_id is None:
            continue
        else:
            reply = {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }

        sys.stdout.write(json.dumps(reply) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
