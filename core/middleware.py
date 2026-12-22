# src/middleware.py
# Shared middleware, decorators, and request helpers

import os
import secrets
from collections.abc import Mapping

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response
from starlette.routing import get_route_path

from src.owner_identity import INTERNAL_TOOL_USER, auth_disabled


# Per-process token that lets the in-app tool layer hit admin-gated
# routes via HTTP loopback (the agent's tool calls don't carry the
# admin user's session cookie). Set once at import; tools read the
# same value from this module. Never persisted or exposed externally.
INTERNAL_TOOL_TOKEN = os.environ.get("ODYSSEUS_INTERNAL_TOKEN") or secrets.token_hex(32)
INTERNAL_TOOL_HEADER = "X-Odysseus-Internal-Token"

# The OSIRIS UI is loaded in a sandboxed iframe from a distinct loopback host.
# That host is routed only to the read-only OSIRIS proxy, so the iframe cannot
# receive the main app's session cookie.
OSIRIS_PROXY_HOST = os.getenv("OSIRIS_PROXY_HOST", "osiris.localhost").strip().rstrip(".").lower()
OSIRIS_PROXY_ROUTE_PREFIX = "/__osiris_proxy__"

# OpenSky previews use the same isolation pattern. The viewer host receives no
# Odysseus session cookie, and the route serves only staged public GET data.
OPENSKY_VIEWER_HOST = os.getenv("OPENSKY_VIEWER_HOST", "opensky.localhost").strip().rstrip(".").lower()
OPENSKY_VIEWER_ROUTE_PREFIX = "/__opensky_viewer__"


def _host_without_port(host: str) -> str:
    return (host or "").split(":", 1)[0].rstrip(".").lower()


def osiris_proxy_origin(request) -> str:
    """Return the browser origin used for the OSIRIS iframe."""
    configured = os.getenv("OSIRIS_PROXY_ORIGIN", "").strip()
    if configured:
        return configured.rstrip("/")
    secure = request.url.scheme == "https" or request.headers.get("X-Forwarded-Proto") == "https"
    port = request.url.port
    default_port = 443 if secure else 80
    authority = OSIRIS_PROXY_HOST
    if port and port != default_port:
        authority = f"{authority}:{port}"
    return f"{'https' if secure else 'http'}://{authority}"


def opensky_viewer_origin(request) -> str:
    """Return the browser origin used for the OpenSky preview viewer."""
    configured = os.getenv("OPENSKY_VIEWER_ORIGIN", "").strip()
    if configured:
        return configured.rstrip("/")
    secure = request.url.scheme == "https" or request.headers.get("X-Forwarded-Proto") == "https"
    port = request.url.port
    default_port = 443 if secure else 80
    authority = OPENSKY_VIEWER_HOST
    if port and port != default_port:
        authority = f"{authority}:{port}"
    return f"{'https' if secure else 'http'}://{authority}"


def osiris_proxy_parent_origins(request) -> str:
    """Return the CSP sources allowed to frame the read-only proxy viewers."""
    configured = os.getenv("OSIRIS_PROXY_PARENT_ORIGINS", "").split()
    if configured:
        return " ".join(item.rstrip("/") for item in configured)
    secure = request.url.scheme == "https" or request.headers.get("X-Forwarded-Proto") == "https"
    port = request.url.port
    default_port = 443 if secure else 80
    scheme = "https" if secure else "http"
    origins = []
    for host in ("127.0.0.1", "localhost"):
        authority = host if not port or port == default_port else f"{host}:{port}"
        origins.append(f"{scheme}://{authority}")
    return " ".join(origins)


class OsirisProxyHostMiddleware(BaseHTTPMiddleware):
    """Route requests for the dedicated OSIRIS iframe host to the proxy.

    The rewrite runs before authentication. The proxy route itself is auth
    exempt and forwards no cookies, authorization headers or other credentials.
    """

    async def dispatch(self, request, call_next):
        host = _host_without_port(request.headers.get("host", ""))
        if host != OSIRIS_PROXY_HOST:
            return await call_next(request)
        if request.method not in {"GET", "HEAD"}:
            from starlette.responses import JSONResponse
            return JSONResponse(status_code=405, content={"detail": "OSIRIS proxy is read-only"})

        root_path = str(request.scope.get("root_path") or "")
        application_path = get_application_route_path(request.scope)
        request.scope["osiris_proxy"] = True
        request.scope["osiris_proxy_target"] = application_path or "/"
        request.scope["path"] = f"{root_path}{OSIRIS_PROXY_ROUTE_PREFIX}{application_path or '/'}"
        return await call_next(request)


class OpenSkyViewerHostMiddleware(BaseHTTPMiddleware):
    """Mark requests for the dedicated OpenSky preview viewer host.

    The viewer is auth exempt. It serves only staged public GET data from a
    random preview ID and never forwards cookies or credentials.
    """

    async def dispatch(self, request, call_next):
        host = _host_without_port(request.headers.get("host", ""))
        if host != OPENSKY_VIEWER_HOST:
            return await call_next(request)
        if request.method not in {"GET", "HEAD"}:
            from starlette.responses import JSONResponse
            return JSONResponse(status_code=405, content={"detail": "OpenSky viewer is read-only"})

        request.scope["opensky_viewer"] = True
        return await call_next(request)


def get_application_route_path(scope: Mapping[str, object]) -> str:
    """Return the application-relative path used by Starlette routing.

    Uvicorn prefixes ``scope["path"]`` with a configured ASGI ``root_path``;
    Starlette removes that prefix before matching routes. Middleware policy
    must use the same path form or a deployment prefix can change which policy
    applies to an otherwise unchanged application route.
    """
    return get_route_path(scope)


def with_asgi_root_path(scope: Mapping[str, object], path: str) -> str:
    """Prefix an application path for a client-facing redirect target."""
    root_path = scope.get("root_path", "")
    if not isinstance(root_path, str) or not root_path:
        return path
    return f"{root_path.rstrip('/')}{path}"


def path_is_route_or_child(path: str, prefix: str) -> bool:
    """Return whether ``path`` is exactly ``prefix`` or below that route."""
    return path == prefix or path.startswith(prefix + "/")


def is_cors_preflight(method: str, headers) -> bool:
    """True for a genuine CORS preflight: an OPTIONS request carrying the
    Access-Control-Request-Method header. Such requests are credential-less by
    design and must reach CORSMiddleware to be answered -- gating them on auth
    401s the preflight and breaks every cross-origin browser/WebView client.
    Pure so it can be unit-tested without standing up the app."""
    return method == "OPTIONS" and "access-control-request-method" in headers


def require_admin(request: Request):
    """Raise 403 if the current user isn't an admin.
    Allows access when auth is explicitly disabled, or when the request carries
    the in-process internal-tool token used by loopback agent tools.
    """
    # In-process bypass for tool-layer loopback calls. Two paths:
    # (a) header-direct (caller set X-Odysseus-Internal-Token), or
    # (b) the auth middleware already validated the token and stamped
    #     request.state.current_user = "internal-tool".
    try:
        hdr = request.headers.get(INTERNAL_TOOL_HEADER)
        if hdr and secrets.compare_digest(hdr, INTERNAL_TOOL_TOKEN):
            return
        if getattr(request.state, "current_user", None) == INTERNAL_TOOL_USER:
            return
    except Exception:
        pass

    auth_mgr = getattr(request.app.state, "auth_manager", None)
    if auth_disabled():
        return
    if not auth_mgr or not auth_mgr.is_configured:
        raise HTTPException(403, "Admin only")
    user = getattr(request.state, "current_user", None)
    if not user or not auth_mgr.is_admin(user):
        raise HTTPException(403, "Admin only")


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add standard security headers to all responses."""

    async def dispatch(self, request: Request, call_next) -> Response:
        # Generate a per-request nonce for inline scripts
        nonce = secrets.token_hex(16)
        request.state.csp_nonce = nonce

        response = await call_next(request)
        path = request.url.path

        # Tool render endpoints
        is_tool_render = path.startswith("/api/tools/") and path.endswith("/render")
        # Document library PDF preview endpoint
        is_document_pdf_preview = path.startswith("/api/document/") and path.endswith("/render-pdf")
        # Visual report pages are self-contained HTML — need inline scripts + external images
        is_report = path.startswith("/api/research/report/")
        is_osiris_proxy = path.startswith(OSIRIS_PROXY_ROUTE_PREFIX)
        is_opensky_viewer = (
            request.scope.get("opensky_viewer") is True
            or path.startswith(OPENSKY_VIEWER_ROUTE_PREFIX)
        )

        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(self), microphone=(self), geolocation=()"

        is_https = (
            request.url.scheme == "https"
            or request.headers.get("X-Forwarded-Proto") == "https"
        )
        if is_https:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        if is_report:
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "script-src 'self' 'unsafe-inline'; "
                "style-src 'self' 'unsafe-inline'; "
                "font-src 'self'; "
                "img-src 'self' data: blob: https:; "
                "connect-src 'self'; "
                "frame-ancestors 'none'"
            )
        elif is_tool_render:
            # Skip framing headers for tools.
            pass
        elif is_document_pdf_preview:
            response.headers["X-Frame-Options"] = "SAMEORIGIN"
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; "
                "frame-ancestors 'self'"
            )
        elif is_opensky_viewer:
            # The viewer owns its origin. It reads only same-origin staged data.
            # No X-Frame-Options header is sent. The parent app is a different
            # loopback host, and CSP frame-ancestors limits who may embed it.
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "script-src 'unsafe-inline'; "
                "style-src 'unsafe-inline'; "
                "font-src 'self'; "
                "img-src 'self' data:; "
                "connect-src 'self'; "
                f"frame-ancestors {osiris_proxy_parent_origins(request)}"
            )
        elif is_osiris_proxy:
            # The proxied OSIRIS page owns its origin. All of its scripts,
            # assets and API calls stay on that origin through the proxy.
            # No X-Frame-Options header is sent: the parent app is a different
            # loopback host, and CSP frame-ancestors limits who may embed it.
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
                "style-src 'self' 'unsafe-inline' https:; "
                "font-src 'self' data: https:; "
                "img-src 'self' data: blob: https:; "
                "media-src 'self' blob:; "
                "connect-src 'self'; "
                "worker-src 'self' blob:; "
                f"frame-ancestors {osiris_proxy_parent_origins(request)}"
            )
        else:
            response.headers["X-Frame-Options"] = "DENY"
            # NOTE: `style-src 'unsafe-inline'` is intentionally retained.
            # `static/index.html` and `static/login.html` ship inline <style>
            # blocks, and several JS modules build runtime `style=""` attrs.
            # Migrating to nonce-only requires templating the HTML files +
            # auditing every JS-set style attribute. Since inline styles
            # don't execute script, the residual risk is visual-only.
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                f"script-src 'self' 'nonce-{nonce}' https://cdn.jsdelivr.net; "
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "font-src 'self' https://cdn.jsdelivr.net; "
                "img-src 'self' data: blob: https:; "
                "media-src 'self' blob:; "
                "connect-src 'self'; "
                f"frame-src 'self' {osiris_proxy_origin(request)} {opensky_viewer_origin(request)}{_videos_frame_origin(request)}; "
                "frame-ancestors 'none'"
            )
        return response


def _videos_frame_origin(request) -> str:
    """Origin of the Videos viewer (my-yt behind Caddy on :9000), tailnet host only."""
    try:
        host = (request.url.hostname or "").lower()
    except Exception:
        return ""
    if host.endswith(".ts.net"):
        return f" https://{host}:9000"
    return ""
