#!/usr/bin/env python3
"""Capability matrix: Odysseus AI vs OpenCode. Read-only. No secrets printed.

Reuses scripts/reconnect_mcp_servers.py session discovery. Odysseus MCPs via
GET /api/mcp/servers. OpenCode MCPs via `opencode mcp list`. Writes a markdown
table. Does NOT verify parity, model names, Graphify app.graphify.com, or any
external service. Unknown = UNKNOWN, not claimed.
"""
from __future__ import annotations
import json, os, re, shutil, subprocess, sys, urllib.request

ODYSSEUS_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.environ.get("ODYSSEUS_BASE", "http://127.0.0.1:7011").rstrip("/")
SESSIONS = os.path.join(ODYSSEUS_ROOT, "data", "sessions.json")


def _session() -> str:
    if os.environ.get("ODYSSEUS_SESSION"):
        return os.environ["ODYSSEUS_SESSION"]
    try:
        s = json.load(open(SESSIONS))
        import time
        for k, v in s.items():
            if v.get("username") == "admin" and v.get("expiry", 0) > time.time():
                return k
    except Exception:
        pass
    return ""


def odysseus_mcps():
    tok = _session()
    req = urllib.request.Request(BASE + "/api/mcp/servers", headers={"Cookie": f"odysseus_session={tok}"})
    try:
        data = json.load(urllib.request.urlopen(req, timeout=20))
    except Exception as e:
        return [], f"error: {e}"
    rows = [(s["name"], s["id"], s["transport"], s["status"], s.get("tool_count", 0)) for s in data]
    return rows, ""


def opencode_mcps():
    exe = shutil.which("opencode") or "/home/opc/.opencode/bin/opencode"
    try:
        _r = subprocess.run([exe, "mcp", "list"], capture_output=True, text=True, timeout=30)
        out = (_r.stdout or "") + "\n" + (_r.stderr or "")
        # strip ANSI escapes and carriage returns
        out = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", out).replace("\r", "")
    except Exception as e:
        return [], f"error: {e}"
    rows = []
    for line in out.splitlines():
        line = line.strip().lstrip("✓⚠✗ ").strip()
        if not line or "connected" in line.lower() and not line.split()[0]:
            continue
        parts = line.split()
        if not parts:
            continue
        name = parts[0]
        status = "connected" if "✓" in line or line.startswith("✓") or " connected" in line.lower() else ("needs_auth" if "authentication" in line.lower() else "unknown")
        rows.append((name, status))
    return rows, ""


def main():
    ody, ody_err = odysseus_mcps()
    oc, oc_err = opencode_mcps()
    ody_names = {n.lower() for n, *_ in ody}
    oc_names = {n.lower() for n, *_ in oc}
    print("# Capability matrix — Odysseus AI vs OpenCode\n")
    print(f"## Odysseus MCPs ({len(ody)} total; {sum(1 for r in ody if r[3]=='connected')} connected) {ody_err}")
    print("| name | id | transport | status | tools |"); print("|---|---|---|---|---|")
    for n, i, t, st, tc in sorted(ody):
        print(f"| {n} | {i} | {t} | {st} | {tc} |")
    print(f"\n## OpenCode MCPs ({len(oc)}) {oc_err}")
    print("| name | status |"); print("|---|---|")
    for n, st in sorted(oc):
        print(f"| {n} | {st} |")
    print("\n## Gaps (name-level, not capability parity)")
    print(f"- Odysseus-only MCP names: {sorted(ody_names - oc_names) or 'none'}")
    print(f"- OpenCode-only MCP names: {sorted(oc_names - ody_names) or 'none'}")
    print("- UNKNOWN: full tool parity, model parity (names confidential), Graphify app.graphify.com, external services.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
