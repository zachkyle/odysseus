"""A live MCP session must renew OAuth access without a browser sign-in."""
import asyncio
import time

import httpx
import mcp.client.auth  # noqa: F401  (load before httpx is patched)

from src import mcp_oauth


class FakeStorage:
    def __init__(self, access="old", expires_at=None):
        self.data = {
            "tokens": {
                "access_token": access,
                "token_type": "Bearer",
                "refresh_token": "r1",
                "expires_in": 900,
                "expires_at": expires_at if expires_at is not None else time.time() + 900,
            },
            "client_info": {"client_id": "c1", "redirect_uris": ["http://localhost/cb"]},
        }

    def _load(self):
        return self.data

    def _update(self, key, value):
        self.data[key] = value

    async def get_tokens(self):
        from mcp.shared.auth import OAuthToken
        t = self.data.get("tokens")
        return OAuthToken.model_validate(t) if t else None

    async def get_client_info(self):
        from mcp.shared.auth import OAuthClientInformationFull
        return OAuthClientInformationFull.model_validate(self.data["client_info"])


def _provider(monkeypatch, storage):
    monkeypatch.setattr(mcp_oauth, "DbTokenStorage", lambda server_id: storage)
    return mcp_oauth.build_provider("srv-live", "https://example.com/mcp")


async def _send(provider):
    """Drive one authenticated request and return the header it carried."""
    request = httpx.Request("POST", "https://example.com/mcp")
    flow = provider.async_auth_flow(request)
    sent = await flow.__anext__()
    header = sent.headers.get("Authorization")
    try:
        await flow.asend(httpx.Response(200, request=sent))
    except StopAsyncIteration:
        pass
    return header


def _mock_http(monkeypatch, posts):
    real = httpx.AsyncClient

    async def handler(request):
        if request.method == "GET":
            return httpx.Response(200, json={"token_endpoint": "https://example.com/oauth/token"})
        posts.append(str(request.url))
        await asyncio.sleep(0.01)
        return httpx.Response(200, json={
            "access_token": "new", "token_type": "Bearer",
            "refresh_token": "r2", "expires_in": 900,
        })

    monkeypatch.setattr(
        httpx, "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(handler)),
    )


def test_live_session_switches_to_renewed_token(monkeypatch):
    posts = []
    _mock_http(monkeypatch, posts)
    storage = FakeStorage()
    provider = _provider(monkeypatch, storage)

    async def go():
        first = await _send(provider)
        storage.data["tokens"]["expires_at"] = time.time() - 1
        provider._next_token_check = 0.0
        return first, await _send(provider)

    assert asyncio.run(go()) == ("Bearer old", "Bearer new")
    assert posts == ["https://example.com/oauth/token"]
    assert storage.data["tokens"]["refresh_token"] == "r2"


def test_fresh_token_is_not_refreshed(monkeypatch):
    posts = []
    _mock_http(monkeypatch, posts)
    provider = _provider(monkeypatch, FakeStorage())

    async def go():
        return [await _send(provider) for _ in range(3)]

    assert asyncio.run(go()) == ["Bearer old"] * 3
    assert posts == []


def test_parallel_refreshes_use_the_refresh_token_once(monkeypatch):
    posts = []
    _mock_http(monkeypatch, posts)
    storage = FakeStorage(expires_at=time.time() - 1)

    async def go():
        return await asyncio.gather(*(
            mcp_oauth.ensure_fresh_tokens("srv-par", "https://example.com/mcp", storage)
            for _ in range(4)
        ))

    assert sorted(asyncio.run(go())) == [False, False, False, True]
    assert len(posts) == 1


def test_renewal_failure_does_not_break_the_request(monkeypatch):
    async def boom(*args, **kwargs):
        raise RuntimeError("offline")

    provider = _provider(monkeypatch, FakeStorage())
    monkeypatch.setattr(mcp_oauth, "ensure_fresh_tokens", boom)
    assert asyncio.run(_send(provider)) == "Bearer old"
