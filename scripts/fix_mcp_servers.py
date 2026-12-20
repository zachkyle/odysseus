#!/usr/bin/env python3
"""Permanent repair for Odysseus MCP servers.

Idempotent. Re-runnable. Does NOT print secrets.

Fixes applied to the Odysseus SQLite DB (data/app.db, table mcp_servers):

  * osiris01   (OSIRIS OSINT):    use Odysseus venv python, not system python3
                                  (system python lacks the `mcp` package).
  * opensky01  (OpenSky Network): use Odysseus venv python; drop bad
                                  OPENSKY_API_BASE/OPENSKY_TOKEN_URL overrides
                                  (they pointed at :8443, which is not the
                                  OpenSky API); keep server defaults; set
                                  OPENSKY_PREVIEW_DIR to a writable path.
  * rvuview01  (RuView MCP):      authenticate with the RuView service's own
                                  bearer token using the secret-path form
                                  /mcp/<RUVIEW_MCP_TOKEN>; clear stale OAuth
                                  tokens stored by Odysseus. The token is read
                                  from the RuView systemd EnvironmentFile
                                  (/home/opc/.config/ruview-mcp/env) and is
                                  never printed.
  * graphify01 (Graphify MCP):    clear a burnt OAuth refresh token
                                  ("refresh token reuse detected") so a clean
                                  interactive authorization can run; keep the
                                  dynamically-registered client_info.
  * b0d98596   (obsidian-vault):  re-enable if needed; ensure absolute root.
                                  Stale error state clears on reconnect.

The OAuth refresh fix lives in Odysseus source (src/mcp_oauth.py +
src/mcp_manager.py) and requires an Odysseus restart. This script only
repairs stored configuration; call the reconnect API afterwards (see
scripts/reconnect_mcp_servers.py) or restart Odysseus, whose
`connect_all_enabled` reconnects every enabled server.

Usage:
    /home/opc/odysseus/venv/bin/python scripts/fix_mcp_servers.py [--db PATH]
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone

ODYSSEUS_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENV_PYTHON = os.path.join(ODYSSEUS_ROOT, "venv", "bin", "python")
DEFAULT_DB = os.path.join(ODYSSEUS_ROOT, "data", "app.db")
RUVIEW_ENV_FILE = "/home/opc/.config/ruview-mcp/env"
VAULT_PATH = "/home/opc/obsidian-git-staging"
OPENSKY_PREVIEW_DIR = os.path.join(ODYSSEUS_ROOT, "data", "opensky_previews")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get(conn: sqlite3.Connection, server_id: str):
    return conn.execute(
        "SELECT id, name, transport, command, args, env, url, is_enabled, oauth_tokens "
        "FROM mcp_servers WHERE id = ?",
        (server_id,),
    ).fetchone()


def _set(conn: sqlite3.Connection, server_id: str, **fields) -> None:
    fields["updated_at"] = _now()
    cols = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(f"UPDATE mcp_servers SET {cols} WHERE id = ?", (*fields.values(), server_id))


def _clear_oauth_tokens(conn: sqlite3.Connection, server_id: str, keep_client_info: bool) -> None:
    row = _get(conn, server_id)
    if row is None:
        return
    raw = row[8]
    data = {}
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                data = parsed
        except Exception:
            data = {}
    if keep_client_info:
        data.pop("tokens", None)
    else:
        data = {}
    _set(conn, server_id, oauth_tokens=json.dumps(data) if data else None)


def _read_ruview_token() -> str | None:
    """Read RUVIEW_MCP_TOKEN from the RuView systemd env file. Never printed."""
    try:
        with open(RUVIEW_ENV_FILE, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line.startswith("RUVIEW_MCP_TOKEN="):
                    value = line.split("=", 1)[1].strip().strip('"').strip("'")
                    return value or None
    except OSError:
        return None
    return None


def fix_osiris(conn: sqlite3.Connection) -> str:
    if _get(conn, "osiris01") is None:
        return "osiris01: not registered; skipped"
    _set(conn, "osiris01", command=VENV_PYTHON)
    return "osiris01: command -> Odysseus venv python"


def fix_opensky(conn: sqlite3.Connection) -> str:
    row = _get(conn, "opensky01")
    if row is None:
        return "opensky01: not registered; skipped"
    os.makedirs(OPENSKY_PREVIEW_DIR, mode=0o700, exist_ok=True)
    env = {"OPENSKY_PREVIEW_DIR": OPENSKY_PREVIEW_DIR}
    # NOTE: OPENSKY_API_BASE / OPENSKY_TOKEN_URL intentionally omitted so the
    # server uses its correct built-in defaults. OPENSKY_CLIENT_ID /
    # OPENSKY_CLIENT_SECRET are inherited from the Odysseus environment.
    _set(conn, "opensky01", command=VENV_PYTHON, env=json.dumps(env))
    return "opensky01: venv python; cleared bad :8443 overrides; preview dir set"


def fix_ruview(conn: sqlite3.Connection) -> str:
    row = _get(conn, "rvuview01")
    if row is None:
        return "rvuview01: not registered; skipped"
    token = _read_ruview_token()
    base_url = (row[6] or "").strip()
    # normalize to .../mcp base, then append secret path
    base = base_url.split("/mcp", 1)[0].rstrip("/")
    mcp_base = base + "/mcp"
    if token:
        new_url = mcp_base + "/" + token
        _set(conn, "rvuview01", url=new_url, oauth_tokens=None)
        return "rvuview01: secret-path bearer URL set; stale OAuth cleared"
    _set(conn, "rvuview01", url=mcp_base, oauth_tokens=None)
    return "rvuview01: WARNING RUVIEW_MCP_TOKEN not found; URL reset; stale OAuth cleared"


def fix_graphify(conn: sqlite3.Connection) -> str:
    if _get(conn, "graphify01") is None:
        return "graphify01: not registered; skipped"
    # Do not clear tokens here. After restart, Odysseus `ensure_fresh_tokens`
    # tries `refresh_token`; a burnt token ("reuse detected"/invalid_grant) is
    # cleared automatically (client registration kept) and a clean interactive
    # authorization is offered. This keeps the script idempotent and safe to
    # re-run after Graphify is already authorized.
    return "graphify01: left intact; OAuth refresh/clear handled by Odysseus"


def fix_obsidian_vault(conn: sqlite3.Connection) -> str:
    row = _get(conn, "b0d98596")
    if row is None:
        return "b0d98596: not registered; skipped"
    args = ["-y", "@modelcontextprotocol/server-filesystem", VAULT_PATH]
    _set(
        conn,
        "b0d98596",
        command="npx",
        args=json.dumps(args),
        env=json.dumps({}),
        is_enabled=1,
        oauth_tokens=None,
    )
    return "obsidian-vault: enabled; npx filesystem server rooted at vault"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=DEFAULT_DB)
    args = ap.parse_args()
    if not os.path.exists(args.db):
        print(f"DB not found: {args.db}", file=sys.stderr)
        return 1
    if not os.path.exists(VENV_PYTHON):
        print(f"Odysseus venv python not found: {VENV_PYTHON}", file=sys.stderr)
        return 1

    conn = sqlite3.connect(args.db)
    try:
        for fix in (fix_osiris, fix_opensky, fix_ruview, fix_graphify, fix_obsidian_vault):
            print("- " + fix(conn))
        conn.commit()
    finally:
        conn.close()
    print("Done. Restart Odysseus or run scripts/reconnect_mcp_servers.py to reconnect.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
