"""Read-only proxy for the OSIRIS browser UI.

The OSIRIS page sends ``X-Frame-Options: SAMEORIGIN`` and loads its data from
same-origin ``/api`` routes. A direct iframe therefore cannot work. This proxy
serves the page and its public read-only assets from a separate loopback host so
the iframe can stay sandboxed and never receive an Odysseus session cookie.
"""
from __future__ import annotations

import logging
import os
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from core.middleware import OSIRIS_PROXY_ROUTE_PREFIX, osiris_proxy_origin

logger = logging.getLogger(__name__)

OSIRIS_UPSTREAM_ORIGIN = os.getenv("OSIRIS_PROXY_UPSTREAM", "https://osirisai.live").rstrip("/")

_STATIC_PREFIXES = (
    "/_next/static/",
    "/data/",
    "/favicon",
    "/site.webmanifest",
    "/android-chrome-",
    "/apple-touch-icon",
    "/vendor/maplibre/",
)

# Only public GET data endpoints used by the OSIRIS map UI. Authentication,
# chat, MCP, SDK ingest, email, calendar and task routes are not proxied.
# The basemap style points at absolute upstream URLs for its sprite, glyphs
# and vector tiles. The iframe CSP allows only same-origin connections, so the
# proxy localizes those URLs and must serve the matching asset paths.
_BASEMAP_SPRITE_FILES = frozenset({
    "/api/basemap/sprite.json",
    "/api/basemap/sprite.png",
    "/api/basemap/sprite@2x.json",
    "/api/basemap/sprite@2x.png",
})
_BASEMAP_ASSET_PREFIXES = (
    "/api/basemap/fonts/",
    "/api/basemap/tiles/",
)

_API_PREFIXES = (
    "/api/activity/heartbeat",
    "/api/ai/overview",
    "/api/aircraft",
    "/api/arcgis",
    "/api/balloons",
    "/api/basemap/style",
    "/api/cctv",
    "/api/cloudflare-radar",
    "/api/conflicts",
    "/api/country-risk",
    "/api/cyber-attacks",
    "/api/cyber-threats",
    "/api/directions",
    "/api/earthquakes",
    "/api/fires",
    "/api/flight-route",
    "/api/flights",
    "/api/frontlines",
    "/api/gdelt",
    "/api/gdelt-events",
    "/api/geo",
    "/api/geosearch",
    "/api/health",
    "/api/infrastructure",
    "/api/live-news",
    "/api/malware/stream",
    "/api/maritime",
    "/api/markets",
    "/api/news",
    "/api/oi/models",
    "/api/oi/runs",
    "/api/osint/bgp",
    "/api/osint/certs",
    "/api/osint/crypto",
    "/api/osint/dns",
    "/api/osint/github",
    "/api/osint/ip",
    "/api/osint/mac",
    "/api/osint/phone",
    "/api/osint/shodan",
    "/api/osint/threats",
    "/api/osint/username",
    "/api/osint/whois",
    "/api/radiation",
    "/api/region-dossier",
    "/api/satellites",
    "/api/space-weather",
    "/api/stats",
    "/api/weather",
)

_DROP_HEADERS = frozenset({
    "access-control-allow-credentials",
    "authorization",
    "cookie",
    "access-control-allow-headers",
    "access-control-allow-methods",
    "access-control-allow-origin",
    "access-control-expose-headers",
    "access-control-max-age",
    "connection",
    "content-encoding",
    "content-length",
    "content-security-policy",
    "content-security-policy-report-only",
    "cross-origin-embedder-policy",
    "cross-origin-opener-policy",
    "cross-origin-resource-policy",
    "keep-alive",
    "permissions-policy",
    "proxy-authenticate",
    "proxy-authorization",
    "server",
    "set-cookie",
    "strict-transport-security",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
    "x-frame-options",
    "x-powered-by",
})


def is_allowed_proxy_path(path: str) -> bool:
    """Return True for the OSIRIS page, static assets and read-only APIs."""
    clean = str(path or "").split("?", 1)[0]
    if not clean:
        return False
    if ".." in clean.split("/"):
        return False
    if clean == "/":
        return True
    if any(clean.startswith(prefix) for prefix in _STATIC_PREFIXES):
        return True
    if clean in _BASEMAP_SPRITE_FILES:
        return True
    if any(clean.startswith(prefix) for prefix in _BASEMAP_ASSET_PREFIXES):
        return True
    return any(clean == prefix or clean.startswith(prefix + "/") for prefix in _API_PREFIXES)


def localize_basemap_style(body: bytes, proxy_origin: str) -> bytes:
    """Point MapLibre style URLs at the read-only proxy origin.

    MapLibre requires an absolute sprite URL. The proxy origin is same-origin
    for the iframe, so the CSP still allows the sprite, glyph and tile fetches.
    """
    localized = body.replace(OSIRIS_UPSTREAM_ORIGIN.encode(), proxy_origin.rstrip("/").encode())
    if OSIRIS_UPSTREAM_ORIGIN.startswith("https://"):
        http_origin = "http://" + OSIRIS_UPSTREAM_ORIGIN[len("https://"):]
        localized = localized.replace(http_origin.encode(), proxy_origin.rstrip("/").encode())
    return localized


def safe_proxy_headers(headers) -> dict[str, str]:
    """Copy upstream response headers without credentials or framing policy."""
    result: dict[str, str] = {}
    for key, value in headers.items():
        lower = key.lower()
        if lower in _DROP_HEADERS:
            continue
        if lower == "location":
            location = str(value)
            if location.startswith(OSIRIS_UPSTREAM_ORIGIN):
                location = location[len(OSIRIS_UPSTREAM_ORIGIN):] or "/"
            elif urlsplit(location).scheme:
                continue
            result[key] = location
            continue
        result[key] = str(value)
    return result


def _request_headers(request: Request) -> dict[str, str]:
    """Forward only passive headers. Never forward cookies or credentials."""
    headers = {
        "Accept": request.headers.get("accept") or "*/*",
        "Accept-Language": request.headers.get("accept-language") or "en",
        "User-Agent": "Odysseus-OSIRIS-Viewer/1.0",
    }
    range_value = request.headers.get("range") or ""
    if range_value.startswith("bytes="):
        headers["Range"] = range_value
    return headers


def _target_url(request: Request) -> str:
    target = str(request.scope.get("osiris_proxy_target") or "/")
    query = request.scope.get("query_string") or b""
    if query:
        target = f"{target}?{query.decode('latin-1')}"
    return f"{OSIRIS_UPSTREAM_ORIGIN}{target}"


def setup_osiris_proxy_routes(app) -> APIRouter:
    router = APIRouter()

    @router.api_route(OSIRIS_PROXY_ROUTE_PREFIX, methods=["GET", "HEAD"])
    @router.api_route(OSIRIS_PROXY_ROUTE_PREFIX + "/{path:path}", methods=["GET", "HEAD"])
    async def osiris_proxy(request: Request, path: str = ""):
        target = str(request.scope.get("osiris_proxy_target") or "/" + path)
        if not is_allowed_proxy_path(target):
            return JSONResponse(status_code=403, content={"error": "OSIRIS proxy path is not allowed"})

        client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=10.0),
            follow_redirects=False,
        )
        try:
            upstream_request = client.build_request(
                request.method, _target_url(request), headers=_request_headers(request)
            )
            upstream = await client.send(upstream_request, stream=True)
        except Exception:
            await client.aclose()
            logger.warning("OSIRIS proxy upstream request failed", exc_info=True)
            return JSONResponse(status_code=502, content={"error": "OSIRIS upstream unavailable"})

        headers = safe_proxy_headers(upstream.headers)
        logger.info(
            "OSIRIS proxy %s %s -> %s", request.method, target.split("?", 1)[0], upstream.status_code
        )

        if request.method == "HEAD":
            await upstream.aclose()
            await client.aclose()
            return Response(status_code=upstream.status_code, headers=headers)

        if request.method == "GET" and target.split("?", 1)[0] == "/api/basemap/style":
            localized = localize_basemap_style(
                await upstream.aread(), osiris_proxy_origin(request)
            )
            await upstream.aclose()
            await client.aclose()
            for key in [
                key
                for key in headers
                if key.lower() in {"age", "cf-cache-status", "etag", "last-modified"}
            ]:
                headers.pop(key, None)
            for key in [key for key in headers if key.lower() == "cache-control"]:
                headers.pop(key, None)
            headers["cache-control"] = "no-store"
            return Response(content=localized, status_code=upstream.status_code, headers=headers)

        async def body():
            try:
                async for chunk in upstream.aiter_bytes():
                    yield chunk
            finally:
                await upstream.aclose()
                await client.aclose()

        return StreamingResponse(body(), status_code=upstream.status_code, headers=headers)

    return router
