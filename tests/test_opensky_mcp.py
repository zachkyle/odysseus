import importlib.util
import json
import re
import stat
import time
from pathlib import Path

SERVER_PATH = Path("/app/data/opensky-mcp/server.py")
if not SERVER_PATH.exists():
    SERVER_PATH = Path(__file__).resolve().parents[1] / "data" / "opensky-mcp" / "server.py"

_spec = importlib.util.spec_from_file_location("opensky_mcp_server", SERVER_PATH)
opensky = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(opensky)


def test_placeholder_credentials_enable_anonymous_public_reads(monkeypatch):
    monkeypatch.setenv("OPENSKY_CLIENT_ID", "your_client_id")
    monkeypatch.setenv("OPENSKY_CLIENT_SECRET", "your_client_secret")

    output = opensky.opensky_status()

    assert output["ok"] is True
    assert output["authenticated"] is False
    assert output["anonymous_public_reads"] is True
    assert "error" not in output


def test_public_request_uses_no_authorization_header(monkeypatch):
    monkeypatch.setenv("OPENSKY_CLIENT_ID", "your_client_id")
    monkeypatch.setenv("OPENSKY_CLIENT_SECRET", "your_client_secret")
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _size):
            return b'{"time":1,"states":[]}'

    def fake_urlopen(request, timeout):
        captured["headers"] = request.headers
        return FakeResponse()

    monkeypatch.setattr(opensky.urllib.request, "urlopen", fake_urlopen)

    output = opensky._request("/api/states/all")

    assert output["ok"] is True
    assert "Authorization" not in captured["headers"]


def test_authenticated_request_uses_token(monkeypatch):
    monkeypatch.setenv("OPENSKY_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("OPENSKY_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setattr(opensky, "_fetch_token", lambda: ("sensitive-token", None))
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _size):
            return b'{"time":1,"states":[]}'

    def fake_urlopen(request, timeout):
        captured["headers"] = request.headers
        return FakeResponse()

    monkeypatch.setattr(opensky.urllib.request, "urlopen", fake_urlopen)

    output = opensky._request("/api/states/own")

    assert output["ok"] is True
    assert captured["headers"]["Authorization"] == "Bearer sensitive-token"


def test_authenticated_token_error_is_returned(monkeypatch):
    monkeypatch.setenv("OPENSKY_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("OPENSKY_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setattr(opensky, "_fetch_token", lambda: (None, {"ok": False, "error": "token_failed"}))

    output = opensky._request("/api/states/all")

    assert output == {"ok": False, "error": "token_failed"}


def test_status_does_not_return_token(monkeypatch):
    monkeypatch.setenv("OPENSKY_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("OPENSKY_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setattr(opensky, "_fetch_token", lambda: ("sensitive-token", None))
    monkeypatch.setattr(opensky, "_token_expires_at", time.time() + 600)

    output = opensky.opensky_status()

    assert output["ok"] is True
    assert output["authenticated"] is True
    assert "sensitive-token" not in json.dumps(output)
    assert "test-client-secret" not in json.dumps(output)


def test_states_are_projected_and_capped(monkeypatch):
    def fake_request(path, params=None, allow_retry=True):
        states = []
        for index in range(300):
            state = [None] * 18
            state[0] = f"abc{index:03d}"
            state[1] = f"FLIGHT{index}"
            state[2] = "United States"
            state[5] = -118.0 + index * 0.001
            state[6] = 34.0 + index * 0.001
            states.append(state)
        return {
            "ok": True,
            "status": 200,
            "url": "https://opensky-network.org/api/states/all",
            "payload": {"time": 1, "states": states},
            "truncated": False,
        }

    monkeypatch.setattr(opensky, "_request", fake_request)
    output = opensky.opensky_states(limit=200)

    assert output["ok"] is True
    assert output["truncated"] is True
    assert output["characters"] <= opensky.MAX_RESULT_CHARS
    data = json.loads(output["result"])
    assert data["total"] == 300
    assert data["shown"] == 200
    assert len(data["states"]) == 200
    assert set(data["states"][0]) == set(opensky.STATE_KEYS)


def test_invalid_bbox_is_rejected_before_request(monkeypatch):
    calls = []

    def fake_request(*args, **kwargs):
        calls.append(args)
        return {"ok": True}

    monkeypatch.setattr(opensky, "_request", fake_request)

    output = opensky.opensky_states(bbox="not,a,bbox")

    assert output["ok"] is False
    assert output["error"] == "invalid_bbox"
    assert calls == []


def test_flights_404_is_an_empty_read(monkeypatch):
    def fake_request(path, params=None, allow_retry=True):
        return {
            "ok": False,
            "error": "http_error",
            "status": 404,
            "url": "https://opensky-network.org/api/flights/all",
            "message": "Not found",
        }

    monkeypatch.setattr(opensky, "_request", fake_request)
    output = opensky.opensky_flights(kind="all", begin=100, end=200)

    assert output["ok"] is True
    data = json.loads(output["result"])
    assert data == {"flights": [], "total": 0, "shown": 0}


def test_api_base_override_allows_known_host_with_port():
    override = "https://opensky-network.org:8443/api"
    assert (
        opensky._fixed_https_url(
            override,
            opensky.DEFAULT_API_BASE,
            opensky.ALLOWED_API_HOSTS,
            {"/api"},
        )
        == override
    )


def test_api_base_override_rejects_unknown_host():
    assert (
        opensky._fixed_https_url(
            "https://evil.example/api",
            opensky.DEFAULT_API_BASE,
            opensky.ALLOWED_API_HOSTS,
            {"/api"},
        )
        == opensky.DEFAULT_API_BASE
    )


def test_api_base_override_allows_origin_without_path():
    override = "https://opensky-network.org:8443"
    assert (
        opensky._fixed_https_url(
            override,
            opensky.DEFAULT_API_BASE,
            opensky.ALLOWED_API_HOSTS,
            {"", "/api"},
        )
        == override
    )


def test_request_uses_one_api_prefix(monkeypatch):
    monkeypatch.setenv("OPENSKY_CLIENT_ID", "your_client_id")
    monkeypatch.setenv("OPENSKY_CLIENT_SECRET", "your_client_secret")
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _size):
            return b'{"time":1,"states":[]}'

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        return FakeResponse()

    monkeypatch.setattr(opensky.urllib.request, "urlopen", fake_urlopen)

    output = opensky._request("/api/states/all")

    assert output["ok"] is True
    assert "/api/api/" not in captured["url"]
    assert captured["url"].startswith("https://opensky-network.org")


def test_response_over_byte_cap_is_rejected(monkeypatch):
    monkeypatch.setattr(opensky, "MAX_RESPONSE_BYTES", 1)

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _size):
            return b'[]'

    monkeypatch.setattr(
        opensky.urllib.request, "urlopen", lambda request, timeout: FakeResponse()
    )

    output = opensky._request("/api/flights/all")

    assert output["ok"] is False
    assert output["error"] == "response_too_large"


def test_token_url_override_allows_expected_path():
    override = (
        "https://auth.opensky-network.org:8443"
        "/auth/realms/opensky-network/protocol/openid-connect/token"
    )
    assert (
        opensky._fixed_https_url(
            override,
            opensky.DEFAULT_TOKEN_URL,
            opensky.ALLOWED_TOKEN_HOSTS,
            {"/auth/realms/opensky-network/protocol/openid-connect/token"},
        )
        == override
    )


def test_track_waypoints_are_capped(monkeypatch):
    def fake_request(path, params=None, allow_retry=True):
        return {
            "ok": True,
            "status": 200,
            "url": "https://opensky-network.org/api/tracks/all",
            "payload": {
                "icao24": "abc123",
                "startTime": 100,
                "endTime": 200,
                "callsign": "TEST1",
                "path": [[index, 34.0, -118.0, 1000, 90, False] for index in range(60)],
            },
            "truncated": False,
        }

    monkeypatch.setattr(opensky, "_request", fake_request)
    output = opensky.opensky_track(icao24="abc123", time=0)

    assert output["ok"] is True
    assert output["truncated"] is True
    data = json.loads(output["result"])
    assert data["total"] == 60
    assert data["shown"] == 50
    assert len(data["path"]) == 50


def test_preview_paths_are_public_read_only(monkeypatch):
    assert set(opensky.PREVIEW_PATHS.values()) <= opensky.ANONYMOUS_PATHS
    assert "/api/states/own" not in opensky.PREVIEW_PATHS.values()


def test_preview_rejects_unknown_kind():
    output = opensky.opensky_preview("own_states")

    assert output["ok"] is False
    assert output["error"] == "invalid_kind"


def test_preview_stages_raw_response_and_returns_compact_metadata(monkeypatch, tmp_path):
    monkeypatch.setattr(opensky, "PREVIEW_DIR", str(tmp_path))
    states = []
    for index in range(5):
        state = [None] * 18
        state[0] = f"abc{index:03d}"
        state[1] = f"FLIGHT{index}"
        state[2] = "United States"
        state[5] = -118.0
        state[6] = 34.0
        states.append(state)
    raw = json.dumps({"time": 1, "states": states}, separators=(",", ":")).encode()

    def fake_request(path, params=None, allow_retry=True):
        return {
            "ok": True,
            "status": 200,
            "url": "https://opensky-network.org/api/states/all",
            "payload": json.loads(raw),
            "raw": raw,
            "truncated": False,
        }

    monkeypatch.setattr(opensky, "_request", fake_request)
    output = opensky.opensky_preview("states", bbox="-10,-10,10,10")

    assert output["ok"] is True
    data = json.loads(output["result"])
    assert re.fullmatch(r"[0-9a-f]{32}", data["preview_id"])
    assert data["bytes"] == len(raw)
    assert data["total_rows"] == 5
    assert len(data["sample"]) == opensky.PREVIEW_SAMPLE_ROWS
    assert set(data["sample"][0]) == set(opensky.STATE_KEYS)
    assert data["viewer_path"] == f"/__opensky_viewer__/{data['preview_id']}"
    assert raw.decode() not in json.dumps(output)

    staged = tmp_path / f"{data['preview_id']}.json"
    assert staged.read_bytes() == raw
    assert stat.S_IMODE(staged.stat().st_mode) == 0o600


def test_preview_cleans_expired_files(monkeypatch, tmp_path):
    monkeypatch.setattr(opensky, "PREVIEW_DIR", str(tmp_path))
    monkeypatch.setattr(opensky, "PREVIEW_TTL_SECONDS", 60)
    now = time.time()
    old = tmp_path / ("a" * 32 + ".json")
    fresh = tmp_path / ("b" * 32 + ".json")
    old.write_bytes(b"old")
    fresh.write_bytes(b"fresh")
    os_utime_old = now - 120
    os_utime_fresh = now - 10
    old.touch()
    fresh.touch()
    import os
    os.utime(old, (os_utime_old, os_utime_old))
    os.utime(fresh, (os_utime_fresh, os_utime_fresh))

    opensky._cleanup_previews(now=now)

    assert not old.exists()
    assert fresh.exists()
