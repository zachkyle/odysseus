"""Tests for the sandboxed OSIRIS UI proxy."""

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from core.middleware import (
    OSIRIS_PROXY_ROUTE_PREFIX,
    OsirisProxyHostMiddleware,
    SecurityHeadersMiddleware,
)
from routes.osiris_proxy_routes import (
    is_allowed_proxy_path,
    localize_basemap_style,
    safe_proxy_headers,
)


def _proxy_echo_app():
    app = FastAPI()
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(OsirisProxyHostMiddleware)

    @app.get(OSIRIS_PROXY_ROUTE_PREFIX + "/{path:path}")
    async def echo(request: Request, path: str = ""):
        return {
            "target": request.scope.get("osiris_proxy_target"),
            "route_path": path,
            "query": request.scope.get("query_string", b"").decode("latin-1"),
        }

    return app


def test_osiris_host_rewrites_get_requests_to_the_read_only_proxy():
    client = TestClient(_proxy_echo_app())
    response = client.get("/api/fires?days=7", headers={"host": "osiris.localhost:7011"})
    assert response.status_code == 200
    assert response.json() == {
        "target": "/api/fires",
        "route_path": "api/fires",
        "query": "days=7",
    }
    assert "frame-ancestors http://127.0.0.1:7011 http://localhost:7011" in response.headers[
        "content-security-policy"
    ]
    assert "x-frame-options" not in response.headers


def test_osiris_host_maps_root_page_and_rejects_writes():
    client = TestClient(_proxy_echo_app())
    root = client.get("/", headers={"host": "osiris.localhost"})
    assert root.status_code == 200
    assert root.json()["target"] == "/"

    blocked = client.post("/api/fires", headers={"host": "osiris.localhost"})
    assert blocked.status_code == 405
    assert blocked.json() == {"detail": "OSIRIS proxy is read-only"}


def test_other_hosts_are_not_rewritten():
    app = FastAPI()
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(OsirisProxyHostMiddleware)

    @app.get("/ping")
    async def ping():
        return {"ok": True}

    response = TestClient(app).get("/ping", headers={"host": "127.0.0.1:7011"})
    assert response.status_code == 200
    assert "frame-src 'self' http://osiris.localhost:7011" in response.headers[
        "content-security-policy"
    ]
    assert response.headers["x-frame-options"] == "DENY"


@pytest.mark.parametrize(
    "path,expected",
    [
        ("/", True),
        ("/_next/static/chunks/app.js", True),
        ("/data/submarine-cables.json?v=1", True),
        ("/vendor/maplibre/6.7.0/maplibre-gl-worker.mjs", True),
        ("/api/basemap/style", True),
        ("/api/basemap/sprite.json", True),
        ("/api/basemap/sprite@2x.png", True),
        ("/api/basemap/fonts/Open Sans Regular/0-255", True),
        ("/api/basemap/tiles/protomaps-20261125/2/1/1", True),
        ("/api/basemap/admin", False),
        ("/api/fires?days=7&region=California", True),
        ("/api/cctv/frame?id=1", True),
        ("/api/osint/dns?domain=example.com", True),
        ("/api/auth/login", False),
        ("/api/chat_stream", False),
        ("/api/sdk/ingest", False),
        ("/api/mcp", False),
        ("/_next/data/build.json", False),
        ("/../etc/passwd", False),
        ("", False),
    ],
)
def test_proxy_allowlist_is_narrow(path, expected):
    assert is_allowed_proxy_path(path) is expected


def test_basemap_style_urls_are_localized_for_the_proxy_origin():
    style = (
        b'{"sprite":"https://osirisai.live/api/basemap/sprite",'
        b'"glyphs":"https://osirisai.live/api/basemap/fonts/{fontstack}/{range}",'
        b'"tiles":["http://osirisai.live/api/basemap/tiles/a/{z}/{x}/{y}"]}'
    )
    localized = localize_basemap_style(style, "http://osiris.localhost:7011")
    assert b"osirisai.live" not in localized
    assert b'"sprite":"http://osiris.localhost:7011/api/basemap/sprite"' in localized
    assert (
        b'"http://osiris.localhost:7011/api/basemap/fonts/{fontstack}/{range}"' in localized
    )
    assert b'"http://osiris.localhost:7011/api/basemap/tiles/a/{z}/{x}/{y}"' in localized


def test_safe_proxy_headers_drop_credentials_and_framing_policy():
    headers = httpx.Headers(
        {
            "content-type": "text/html; charset=utf-8",
            "set-cookie": "session=secret",
            "authorization": "Bearer secret",
            "content-security-policy": "default-src *",
            "x-frame-options": "DENY",
            "content-encoding": "gzip",
            "content-length": "123",
            "location": "https://osirisai.live/api/fires?days=1",
        }
    )
    safe = safe_proxy_headers(headers)
    assert safe["content-type"] == "text/html; charset=utf-8"
    assert safe["location"] == "/api/fires?days=1"
    for name in (
        "set-cookie",
        "authorization",
        "content-security-policy",
        "x-frame-options",
        "content-encoding",
        "content-length",
    ):
        assert name not in safe


def test_safe_proxy_headers_drop_external_redirects():
    safe = safe_proxy_headers(httpx.Headers({"location": "https://example.test/login"}))
    assert "location" not in safe
