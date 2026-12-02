"""Narrow, owner-scoped policy for low-exposure public research reads.

This module does not grant authority by itself. It only recognizes calls whose
effects stay inside a small public-read surface. The agent gate decides whether
to use that recognition, and tool policy, ownership, and sandbox rules still
apply after it.
"""

from __future__ import annotations

import ipaddress
import json
from typing import Any, Iterable
from urllib.parse import urlsplit

# Owner preference key. The narrow read-only web_fetch allowance is opt-in
# per owner. OSIRIS tools are separate: the capability registry marks them
# read-only, so the external-context gate permits them without this key.
PUBLIC_RESEARCH_PREF_KEY = "public_research_auto_allow"

OSIRIS_MCP_TOOL_NAMES = frozenset(
    {
        "mcp__osiris01__osiris_lookup",
        "mcp__osiris01__osiris_feed",
        "mcp__osiris01__osiris_dashboard_layer",
    }
)

# OpenSky MCP tools are authenticated GET-only reads to fixed public endpoints.
# They return observations and are classified as brokered network reads.
OPENSKY_MCP_TOOL_NAMES = frozenset(
    {
        "mcp__opensky01__opensky_status",
        "mcp__opensky01__opensky_states",
        "mcp__opensky01__opensky_own_states",
        "mcp__opensky01__opensky_flights",
        "mcp__opensky01__opensky_track",
        "mcp__opensky01__opensky_preview",
    }
)

# Hosts exposed by keyless public endpoints or well-known public scholarly
# indexes. LexisNexis is licensed and is deliberately not listed. Google
# Scholar has no official public API, so Crossref/OpenAlex/Semantic Scholar are
# listed instead of a scraped Scholar endpoint.
PUBLIC_RESEARCH_HOSTS = (
    "osirisai.live",
    "wikipedia.org",
    "wikimedia.org",
    "cia.gov",
    "worldbank.org",
    "stlouisfed.org",
    "wto.org",
    "crossref.org",
    "openalex.org",
    "semanticscholar.org",
    "arxiv.org",
)

# These tools only request public source data. They can still return attacker
# controlled text, so their results remain externally untrusted.
PUBLIC_READ_TOOLS = frozenset(
    {
        "web_search",
        "get_weather",
        "search_hf_models",
        "youtube_tool",
    }
)


def _host_matches(hostname: str) -> bool:
    host = hostname.strip().rstrip(".").casefold()
    if not host:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    for allowed in PUBLIC_RESEARCH_HOSTS:
        if host == allowed or host.endswith("." + allowed):
            return True
    return False


def _url_is_public_research(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    url = value.strip()
    if not url or any(character in url for character in "\r\n\t"):
        return False
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    if parsed.scheme.casefold() not in {"http", "https"}:
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    try:
        hostname = parsed.hostname or ""
    except ValueError:
        return False
    return _host_matches(hostname)


def _fetch_urls(content: Any) -> tuple[str, ...]:
    payload: Any = content
    if isinstance(payload, str):
        raw = payload.strip()
        if not raw.startswith("{"):
            return (raw,)
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError):
            return ()
    if not isinstance(payload, dict):
        return ()
    if "urls" in payload:
        values = payload.get("urls")
        if not isinstance(values, (list, tuple)):
            return ()
        urls: list[str] = []
        for item in values:
            url = item.get("url") if isinstance(item, dict) else item
            if isinstance(url, str):
                urls.append(url)
        return tuple(urls)
    url = payload.get("url")
    return (url,) if isinstance(url, str) else ()


def is_osiris_tool(tool_name: Any) -> bool:
    """Return whether *tool_name* is one of the read-only OSIRIS tools."""
    return isinstance(tool_name, str) and tool_name.strip() in OSIRIS_MCP_TOOL_NAMES


def public_fetch_targets(tool_name: Any, content: Any = None) -> tuple[str, ...]:
    """Return allowlisted public fetch targets for one concrete tool call."""
    name = tool_name.strip() if isinstance(tool_name, str) else ""
    if name != "web_fetch":
        return ()
    urls = _fetch_urls(content)
    if not urls or not all(_url_is_public_research(url) for url in urls):
        return ()
    return urls


def is_narrow_public_research_call(tool_name: Any, content: Any = None) -> bool:
    """Return whether a concrete call stays inside the narrow public surface."""
    name = tool_name.strip() if isinstance(tool_name, str) else ""
    if is_osiris_tool(name) or name in OPENSKY_MCP_TOOL_NAMES or name in PUBLIC_READ_TOOLS:
        return True
    return bool(public_fetch_targets(name, content))


def public_research_enabled_for_owner(owner: Any) -> bool:
    """Read the owner's opt-in for narrow public web_fetch research."""
    try:
        from routes.prefs_routes import _load_for_user

        value = (_load_for_user(owner) or {}).get(PUBLIC_RESEARCH_PREF_KEY, False)
    except Exception:
        # A broken preference store must not silently expand authority. Keep
        # the narrow allowance only when the store confirms it is enabled.
        return False
    if isinstance(value, str):
        return value.strip().casefold() not in {"0", "false", "no", "off"}
    return bool(value)


def iter_public_research_hosts() -> Iterable[str]:
    """Return the public host allowlist for tests and settings surfaces."""
    return tuple(PUBLIC_RESEARCH_HOSTS)
