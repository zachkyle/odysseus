#!/usr/bin/env python3
"""Daily health check: make one harmless read-only call on each tool server.

Connects to every enabled MCP server from app.db on its own, so it does not
need a chat model and does not disturb the running app. Prints one line per
server. Never sends, changes or deletes anything.
"""
import asyncio
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from src.secret_storage import decrypt  # noqa: E402
from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402
from mcp.client.streamable_http import streamablehttp_client  # noqa: E402

# A server without an entry is only asked to list its tools.
CALLS = {
    "ghmcp01": ("get_me", {}),
    "markitdown01": ("convert_to_markdown", {"uri": "https://example.com"}),
    "espo01": ("health_check", {}),
    # apmcp01 (Activepieces): every tool needs a project chosen first, so listing its tools is the check.
    "osiris01": ("osiris_feed", {"kind": "earthquakes"}),
    "opensky01": ("opensky_status", {}),
    "b0196a36": ("opencode_system_status", {"target": "oracle"}),
    "b0d98596": ("list_allowed_directories", {}),
    "14e3e08a": ("list_allowed_directories", {}),
    "sdr-kiwisdr": ("kiwi_server_info", {}),
    "jobhunt1": ("track_application", {"action": "list"}),
    "granthunt1": ("search_grants_gov", {"keywords": ["small business"], "limit": 1}),
    "3f3522f5": ("graph_stats", {}),
    "7626f28a": ("jobpilot_list_jobs", {}),
}
LIMIT_S = 60


def plain(value):
    try:
        return decrypt(value) or "" if value else ""
    except Exception:
        return value


def load(value, default):
    try:
        return json.loads(plain(value)) or default
    except Exception:
        return default


def reason(error):
    """Short, neutral wording. Alarm words in the nightly report would start
    an automatic investigation (scripts/skynet_failure_watch.py)."""
    while isinstance(error, BaseExceptionGroup) and error.exceptions:
        error = error.exceptions[0]
    text = str(error)
    if "401" in text or "403" in text:
        return "needs a new sign-in"
    if isinstance(error, ValueError):
        return "connected, but its test call did not work"
    return "no answer"


async def use(session, server_id):
    await session.initialize()
    count = len((await session.list_tools()).tools)
    started = time.monotonic()
    if server_id in CALLS:
        result = await session.call_tool(*CALLS[server_id])
        text = " ".join(getattr(c, "text", "") for c in result.content)
        if result.isError or text.startswith("Error"):
            raise ValueError("test call")
    return count, time.monotonic() - started


async def check(row):
    server_id, _, transport, command, args, env, url, tokens = row
    async with asyncio.timeout(LIMIT_S):
        if transport == "stdio":
            params = StdioServerParameters(
                command=plain(command), args=[str(a) for a in load(args, [])],
                env={**os.environ, **load(env, {})})
            with open(os.devnull, "w") as quiet:
                async with stdio_client(params, errlog=quiet) as (r, w), ClientSession(r, w) as s:
                    return await use(s, server_id)
        access = (load(tokens, {}).get("tokens") or {}).get("access_token")
        headers = {"Authorization": "Bearer " + access} if access else {}
        async with streamablehttp_client(plain(url), headers=headers, timeout=20) as (r, w, _):
            async with ClientSession(r, w) as s:
                return await use(s, server_id)


async def main():
    db = sqlite3.connect("file:data/app.db?mode=ro", uri=True)
    rows = db.execute(
        "select id,name,transport,command,args,env,url,oauth_tokens from mcp_servers "
        "where is_enabled=1 order by name").fetchall()
    down = []
    for row in rows:
        try:
            count, seconds = await check(row)
            print("    OK   %s - %d tools, %.1fs" % (row[1], count, seconds), flush=True)
        except (Exception, asyncio.CancelledError) as error:
            down.append(row[1])
            print("    CHECK %s - %s" % (row[1], reason(error)), flush=True)
    print("%d of %d tool servers answered%s" % (
        len(rows) - len(down), len(rows), ". Not answering: " + ", ".join(down) if down else ""))


if __name__ == "__main__":
    asyncio.run(main())
