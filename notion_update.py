#!/usr/bin/env python3
"""
Best-effort Notion status updater (phone-side).

Marks a Content Calendar entry as "Published" after a successful upload.
This runs on the phone, so it needs its OWN Notion integration token (the
MCP/OAuth connection used in chat does not apply here).

Activation (one-time):
  1. Create a Notion *internal integration*: https://www.notion.so/my-integrations
     -> copy the "Internal Integration Secret" (starts with `ntn_` / `secret_`).
  2. Open the Content Calendar database in Notion -> ••• -> Connections ->
     add your integration (so it can read/write the database).
  3. Create logs/notion_config.json next to this script:
       {
         "token": "ntn_xxx",
         "database_id": "your-notion-database-id",
         "status_property": "Status",
         "status_value": "Published",
         "match_property": "Name"
       }

If the config file is missing, this module does nothing (no error) — the
CSV/JSON log in logs/ is always written regardless.
"""
import os
import json
import urllib.request
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "logs", "notion_config.json")
API = "https://api.notion.com/v1"
VERSION = "2022-06-28"


def _load_config():
    if not os.path.exists(CONFIG_PATH):
        return None
    try:
        return json.load(open(CONFIG_PATH))
    except Exception as e:
        print(f"[notion] bad config: {e}")
        return None


def _req(method, url, token, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Notion-Version", VERSION)
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def mark_published(title, status_value=None):
    """Find the page whose match_property equals `title` and set its status.
    Returns True on success, False otherwise. Never raises."""
    cfg = _load_config()
    if not cfg:
        print("[notion] not configured (logs/notion_config.json missing) — skipped")
        return False
    try:
        token = cfg["token"]
        db = cfg["database_id"]
        status_prop = cfg.get("status_property", "Status")
        status_val = status_value or cfg.get("status_value", "Published")
        match_prop = cfg.get("match_property", "Name")

        # Find the page by title (exact match on the title property).
        q = _req("POST", f"{API}/databases/{db}/query", token, {
            "filter": {"property": match_prop, "title": {"equals": title}},
            "page_size": 1,
        })
        results = q.get("results", [])
        if not results:
            print(f"[notion] no page named '{title[:50]}' — skipped")
            return False
        page_id = results[0]["id"]

        _req("PATCH", f"{API}/pages/{page_id}", token, {
            "properties": {status_prop: {"select": {"name": status_val}}}
        })
        print(f"[notion] '{title[:40]}' -> {status_val}")
        return True
    except urllib.error.HTTPError as e:
        print(f"[notion] HTTP {e.code}: {e.read().decode()[:200]}")
    except Exception as e:
        print(f"[notion] error: {e}")
    return False


if __name__ == "__main__":
    import sys
    print(mark_published(sys.argv[1] if len(sys.argv) > 1 else "test"))
