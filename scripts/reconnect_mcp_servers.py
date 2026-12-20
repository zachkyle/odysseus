#!/usr/bin/env python3
"""Reconnect Odysseus MCP servers and report status. Re-runnable. No secrets printed.

Finds a valid admin session automatically (reads data/sessions.json, picks a
non-expired admin entry; does not print it), then calls
POST /api/mcp/servers/{id}/reconnect for each enabled server (or the given
ids), then prints a status table.

For servers whose status becomes `needs_auth`, it prints `auth_url` so a human
can complete the one-time OAuth authorization in a browser. OAuth refresh for
previously-authorized servers is handled inside Odysseus
(src/mcp_oauth.ensure_fresh_tokens); no browser step is needed for those.

Usage:
    python scripts/reconnect_mcp_servers.py                 # all enabled
    python scripts/reconnect_mcp_servers.py osiris01 opensky01 ...
    ODYSSEUS_BASE=http://127.0.0.1:7011 python scripts/reconnect_mcp_servers.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request

ODYSSEUS_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.environ.get("ODYSSEUS_BASE", "http://127.0.0.1:7011").rstrip("/")
SESSIONS_PATH = os.path.join(ODYSSEUS_ROOT, "data", "sessions.json")
DB_PATH = os.path.join(ODYSSEUS_ROOT, "data", "app.db")


def _session_token() -> str:
    """Pick a valid admin session token from disk. Never printed."""
    env_tok = os.environ.get("ODYSSEUS_SESSION")
    if env_tok:
        return env_tok
    try:
        with open(SESSIONS_PATH, "r", encoding="utf-8") as fh:
            sessions = json.load(fh)
    except OSError:
        return ""
    now = time.time()
    for token, meta in sessions.items():
        if meta.get("username") == "admin" and meta.get("expiry", 0) > now:
            return token
    return ""


def _request(method: str, path: str, token: str, timeout: int = 120):
    req = urllib.request.Request(
        BASE + path,
        method=method,
        data=b"" if method == "POST" else None,
        headers={"Cookie": f"odysseus_session={token}"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _enabled_ids(token: str) -> list[str]:
    servers = _request("GET", "/api/mcp/servers", token)
    return [s["id"] for s in servers if s.get("is_enabled")]


def main() -> int:
    token = _session_token()
    if not token:
        print("No valid admin session found. Log in to Odysseus once, or set ODYSSEUS_SESSION.", file=sys.stderr)
        return 1

    ids = sys.argv[1:] or _enabled_ids(token)
    print(f"{'server':24} {'status':12} {'tools':5} note")
    needs_auth = []
    for sid in ids:
        try:
            res = _request("POST", f"/api/mcp/servers/{sid}/reconnect", token)
        except Exception as e:  # noqa: BLE001
            print(f"{sid:24} {'ERROR':12} {'-':5} {e}")
            continue
        name = sid
        status = res.get("status", "?")
        tools = res.get("tool_count", 0)
        note = ""
        if status == "needs_auth":
            note = "authorize in browser: " + (res.get("auth_url") or "")
            needs_auth.append(sid)
        elif not res.get("connected"):
            note = (res.get("error") or "")[:80]
        print(f"{name:24} {status:12} {tools:<5} {note}")

    if needs_auth:
        print("\nOne-time interactive OAuth needed for: " + ", ".join(needs_auth))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
