"""mcp_oauth.py — generic OAuth for remote (Streamable HTTP) MCP servers.

Bridges the mcp SDK's OAuthClientProvider (RFC 9728 discovery, Dynamic Client
Registration, authorization-code + PKCE, token refresh) to Odysseus's web
callback route. Tokens and the dynamic registration persist per-server,
encrypted, so the interactive flow runs only once.
"""
import asyncio
import json
import logging
import os
import time
from typing import Dict, Optional, Tuple
from urllib.parse import urlparse, parse_qs

logger = logging.getLogger(__name__)


def _resolve_redirect_base() -> str:
    """Origin the browser is sent back to after authorizing.

    Falls back to the port the app binds natively (APP_PORT, read the same way
    by app.py and launcher.py) rather than a fixed port: the macOS launcher
    defaults to 7860, and a callback on the wrong port reaches nothing. The
    hostname stays `localhost` rather than internal_api_base()'s 127.0.0.1 —
    this URI is registered with the authorization server (via DCR, or by hand
    for Google clients), so changing the host invalidates registrations that
    already exist.
    """
    return (
        os.environ.get("OAUTH_REDIRECT_BASE_URL")
        or os.environ.get("APP_PUBLIC_URL")
        or f"http://localhost:{os.environ.get('APP_PORT', '7011')}"
    ).rstrip("/")


# OAuth redirect URI registered with every authorization server via DCR. Loopback
# is allowed for native/desktop clients (RFC 8252); remote users finish via the
# paste-back flow. Deployments whose externally reachable origin differs from the
# port Odysseus binds — reverse proxy, public domain, or Docker, whose host port
# map is invisible inside the container — must set OAUTH_REDIRECT_BASE_URL (or
# APP_PUBLIC_URL), otherwise the redirect never lands back on Odysseus.
_REDIRECT_BASE = _resolve_redirect_base()
REDIRECT_URI = f"{_REDIRECT_BASE}/api/mcp/oauth/callback"

# How long the background connect waits for the user to authorize before giving up.
# A retry cancels the previous attempt, so a long window costs nothing: it only
# means a link you were slow to open still works.
AUTH_WAIT_SECONDS = 900

_pending: Dict[str, asyncio.Future] = {}   # state -> Future[(code, state)]
_pending_ts: Dict[str, float] = {}         # state -> monotonic timestamp, for pruning
_auth_urls: Dict[str, str] = {}            # server_id -> authorization URL


def _prune_stale() -> None:
    """Drop abandoned flows whose authorization window has elapsed so the
    module-level registries don't grow unbounded (e.g. a user who never
    finishes the browser step)."""
    now = time.monotonic()
    for state in [s for s, ts in _pending_ts.items() if now - ts > AUTH_WAIT_SECONDS]:
        fut = _pending.pop(state, None)
        _pending_ts.pop(state, None)
        if fut is not None and not fut.done():
            fut.cancel()


def _discard_pending(state: Optional[str]) -> None:
    if state is None:
        return
    _pending.pop(state, None)
    _pending_ts.pop(state, None)


def register_pending(state: str) -> asyncio.Future:
    _prune_stale()
    fut = asyncio.get_running_loop().create_future()
    _pending[state] = fut
    _pending_ts[state] = time.monotonic()
    return fut


def resolve_pending(state: str, code: str) -> bool:
    fut = _pending.get(state)
    if fut is not None and not fut.done():
        fut.set_result((code, state))
        return True
    return False


def pop_auth_url(server_id: str) -> Optional[str]:
    return _auth_urls.get(server_id)


def clear_auth_url(server_id: str) -> None:
    _auth_urls.pop(server_id, None)


class DbTokenStorage:
    """SDK TokenStorage backed by the encrypted McpServer.oauth_tokens column."""

    def __init__(self, server_id: str, session_factory=None):
        self.server_id = server_id
        if session_factory is None:
            from core.database import SessionLocal
            session_factory = SessionLocal
        self._sf = session_factory

    def _load(self) -> dict:
        from core.database import McpServer
        db = self._sf()
        try:
            srv = db.query(McpServer).filter(McpServer.id == self.server_id).first()
            if srv and srv.oauth_tokens:
                parsed = json.loads(srv.oauth_tokens)
                if isinstance(parsed, dict):
                    return parsed
        finally:
            db.close()
        return {}

    def _update(self, key: str, value: dict) -> None:
        """Load, set one key, and persist the oauth_tokens JSON in a single
        session/commit (avoids the load+save double round-trip per write)."""
        from core.database import McpServer
        db = self._sf()
        try:
            srv = db.query(McpServer).filter(McpServer.id == self.server_id).first()
            if srv is None:
                return
            data = json.loads(srv.oauth_tokens) if srv.oauth_tokens else {}
            if not isinstance(data, dict):
                data = {}
            data[key] = value
            srv.oauth_tokens = json.dumps(data)
            db.commit()
        finally:
            db.close()

    async def get_tokens(self):
        from mcp.shared.auth import OAuthToken
        data = self._load().get("tokens")
        return OAuthToken.model_validate(data) if data else None

    async def set_tokens(self, tokens) -> None:
        data = json.loads(tokens.model_dump_json())
        # Preserve the existing refresh token when the server did not rotate it
        # (OAuth 2.0 allows refresh responses without a new refresh_token).
        prior = self._load().get("tokens") or {}
        if not data.get("refresh_token") and prior.get("refresh_token"):
            data["refresh_token"] = prior["refresh_token"]
        # Record an absolute expiry so we can proactively refresh on the next
        # connect. The MCP SDK only tracks expiry for tokens it receives during
        # this process; it does not set token_expiry_time when loading tokens
        # from storage, so an expired stored token otherwise looks valid.
        expires_in = data.get("expires_in")
        if isinstance(expires_in, (int, float)) and expires_in > 0:
            data["expires_at"] = time.time() + float(expires_in)
        self._update("tokens", data)

    async def get_client_info(self):
        from mcp.shared.auth import OAuthClientInformationFull
        data = self._load().get("client_info")
        return OAuthClientInformationFull.model_validate(data) if data else None

    async def set_client_info(self, client_info) -> None:
        self._update("client_info", json.loads(client_info.model_dump_json()))


def _origin(url: str) -> str:
    parts = urlparse(url)
    return f"{parts.scheme}://{parts.netloc}"


async def _discover_token_endpoint(http, server_url: str) -> str:
    """Find the OAuth token endpoint. RFC 8414 / OIDC discovery, then fallback."""
    origin = _origin(server_url)
    candidates = [
        f"{origin}/.well-known/oauth-authorization-server",
        f"{origin}/.well-known/openid-configuration",
    ]
    for meta_url in candidates:
        try:
            resp = await http.get(meta_url)
            if resp.status_code == 200:
                meta = resp.json()
                endpoint = meta.get("token_endpoint")
                if endpoint:
                    return str(endpoint)
        except Exception:
            continue
    return f"{origin}/token"


_refresh_locks: Dict[str, asyncio.Lock] = {}


async def ensure_fresh_tokens(server_id: str, url: str, storage: Optional["DbTokenStorage"] = None) -> bool:
    """Refresh a stored OAuth access token, one refresh at a time per server.

    A connect and a live session can both notice the same expiry. Rotating
    refresh tokens are single-use, so a second refresh must wait and then see
    the token the first one stored.
    """
    async with _refresh_locks.setdefault(server_id, asyncio.Lock()):
        return await _ensure_fresh_tokens_locked(server_id, url, storage)


async def _ensure_fresh_tokens_locked(server_id: str, url: str, storage: Optional["DbTokenStorage"] = None) -> bool:
    """Proactively refresh a stored OAuth access token before connecting.

    The bundled MCP SDK only attempts a refresh when its in-memory
    `token_expiry_time` says the token is expired; tokens loaded from storage
    are treated as valid, so an expired stored access token triggers a full
    interactive re-authorization instead of a silent refresh. This restores
    the documented `refresh_token` grant before `build_provider` reads storage.

    Behavior:
      - No stored tokens / no refresh token / no client info -> no-op.
      - Stored token not yet expired (absolute `expires_at`, 60s skew) -> no-op.
      - Refresh success -> persist rotated access + refresh token atomically,
        stamp `expires_at`. Returns True.
      - Refresh rejected (e.g. `invalid_grant`, reuse detected, revoked) ->
        clear the stale `tokens` (keep `client_info`) so the SDK performs a
        clean interactive authorization instead of retrying a burnt token.
        Returns False.

    Concurrency: call this through `ensure_fresh_tokens`, which holds a lock
    per server so two refreshes cannot race a rotating refresh token (the
    "reuse detected" class of failure).
    """
    storage = storage or DbTokenStorage(server_id)
    data = storage._load()
    tokens = data.get("tokens") or {}
    client_info = data.get("client_info") or {}
    refresh_token = tokens.get("refresh_token")
    client_id = client_info.get("client_id")
    if not refresh_token or not client_id:
        return False

    expires_at = tokens.get("expires_at")
    if isinstance(expires_at, (int, float)) and time.time() < float(expires_at) - 60:
        return False  # current access token still fresh

    token_endpoint = None
    try:
        import httpx
        async with httpx.AsyncClient(timeout=20.0) as http:
            token_endpoint = await _discover_token_endpoint(http, url)
            form = {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client_id,
            }
            resp = await http.post(
                token_endpoint,
                data=form,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            if resp.status_code == 200:
                new = resp.json()
                merged = dict(tokens)
                merged.update(new)
                # Keep existing refresh token if server did not rotate it.
                if not merged.get("refresh_token"):
                    merged["refresh_token"] = refresh_token
                expires_in = merged.get("expires_in")
                if isinstance(expires_in, (int, float)) and expires_in > 0:
                    merged["expires_at"] = time.time() + float(expires_in)
                storage._update("tokens", merged)
                logger.info("MCP OAuth: proactively refreshed token for %s", server_id)
                return True
            logger.warning(
                "MCP OAuth: proactive refresh for %s failed (%s); clearing stale tokens",
                server_id, resp.status_code,
            )
    except Exception as e:
        logger.warning("MCP OAuth: proactive refresh for %s error: %s", server_id, e)
        # Network/discovery error: don't clear tokens; fall through to SDK.
        return False

    # Refresh was rejected -> the stored refresh token is burnt. Clear it so
    # the SDK starts a clean interactive authorization instead of reusing it.
    try:
        storage._update("tokens", {})
    except Exception:
        pass
    return False


# Some authorization servers (Graphify, since December 2026) register only loopback
# redirect URIs. For those hosts use the loopback callback; the user finishes with the
# paste-back box. Other servers keep REDIRECT_URI, so their registrations stay valid.
_LOOPBACK_HOSTS = {h.strip().lower() for h in os.environ.get(
    "OAUTH_LOOPBACK_HOSTS", "api.graphify.com").split(",") if h.strip()}


def redirect_uri_for(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if host in _LOOPBACK_HOSTS:
        return f"http://localhost:{os.environ.get('APP_PORT', '7011')}/api/mcp/oauth/callback"
    return REDIRECT_URI


def build_provider(server_id: str, url: str, on_redirect=None):
    """Construct an OAuthClientProvider that drives the browser flow via the
    Odysseus callback route.

    on_redirect(authorization_url): optional sync callback invoked the moment
    the authorization URL is known (after discovery + DCR). The manager uses it
    to publish 'needs_auth' + auth_url to connection state regardless of how
    long discovery/DCR took.
    """
    from mcp.client.auth import OAuthClientProvider
    from mcp.shared.auth import OAuthClientMetadata

    client_metadata = OAuthClientMetadata(
        client_name="Odysseus",
        redirect_uris=[redirect_uri_for(url)],
        grant_types=["authorization_code", "refresh_token"],
        response_types=["code"],
        # Leave scope unset: the SDK applies the MCP scope-selection strategy and
        # overwrites this from the server's WWW-Authenticate / protected-resource
        # metadata before building the auth URL. Hardcoding an OIDC scope here
        # would break the many MCP servers that are not OpenID providers.
        scope=None,
        token_endpoint_auth_method="none",
    )

    async def redirect_handler(authorization_url: str) -> None:
        state = (parse_qs(urlparse(authorization_url).query).get("state") or [None])[0]
        if state:
            register_pending(state)
        _auth_urls[server_id] = authorization_url
        if on_redirect is not None:
            try:
                on_redirect(authorization_url)
            except Exception as e:
                logger.warning(f"MCP OAuth on_redirect callback failed: {e}")
        logger.info(f"MCP OAuth: server {server_id} awaiting authorization (state={state})")

    async def callback_handler() -> Tuple[str, Optional[str]]:
        auth_url = _auth_urls.get(server_id)
        state = (parse_qs(urlparse(auth_url).query).get("state") or [None])[0] if auth_url else None
        fut = _pending.get(state)
        if fut is None:
            raise RuntimeError("No pending OAuth flow for this server")
        try:
            code, ret_state = await asyncio.wait_for(fut, timeout=AUTH_WAIT_SECONDS)
            return code, ret_state
        finally:
            _discard_pending(state)
            # _auth_urls is keyed by server, so a flow that expires or is
            # abandoned must not erase the URL of a newer flow for the same
            # server. Only drop the entry that belongs to this state.
            current = _auth_urls.get(server_id)
            current_state = (
                (parse_qs(urlparse(current).query).get("state") or [None])[0]
                if current else None
            )
            if current_state == state:
                _auth_urls.pop(server_id, None)

    class _RefreshingOAuthProvider(OAuthClientProvider):
        """Renews stored access before it expires on a live session.

        The SDK does not know when a token loaded from storage expires. Once
        it does, the SDK gets a 401 and starts a browser sign-in, so the
        session hangs until the watchdog rebuilds it.
        """

        _next_token_check = 0.0

        async def _renew_stored_tokens(self) -> None:
            now = time.time()
            if now < self._next_token_check:
                return
            storage = self.context.storage
            await ensure_fresh_tokens(server_id, url, storage)
            tokens = await storage.get_tokens()
            expires_at = (storage._load().get("tokens") or {}).get("expires_at")
            renew_at = expires_at - 60 if isinstance(expires_at, (int, float)) else now + 30
            self._next_token_check = max(renew_at, now + 5)
            if self._initialized and tokens and tokens.access_token:
                self.context.current_tokens = tokens
                self.context.token_expiry_time = None

        async def async_auth_flow(self, request):
            try:
                await self._renew_stored_tokens()
            except Exception as e:
                logger.warning("MCP OAuth: live renewal for %s failed: %s", server_id, e)
            flow = super().async_auth_flow(request)
            try:
                outgoing = await flow.__anext__()
                while True:
                    response = yield outgoing
                    outgoing = await flow.asend(response)
            except StopAsyncIteration:
                return
            finally:
                await flow.aclose()

    return _RefreshingOAuthProvider(
        server_url=url,
        client_metadata=client_metadata,
        storage=DbTokenStorage(server_id),
        redirect_handler=redirect_handler,
        callback_handler=callback_handler,
    )
