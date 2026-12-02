import importlib.util
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MODULE_PATH = ROOT / "routes" / "opensky_viewer_routes.py"
_spec = importlib.util.spec_from_file_location("opensky_viewer_routes", MODULE_PATH)
viewer = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(viewer)


def test_preview_path_rejects_invalid_ids(tmp_path, monkeypatch):
    monkeypatch.setattr(viewer, "PREVIEW_DIR", tmp_path)

    assert viewer.preview_path("../etc/passwd") is None
    assert viewer.preview_path("z" * 32) is None
    assert viewer.preview_path("a" * 32) == tmp_path / ("a" * 32 + ".json")


def test_cleanup_expired_removes_only_old_previews(tmp_path, monkeypatch):
    monkeypatch.setattr(viewer, "PREVIEW_DIR", tmp_path)
    monkeypatch.setattr(viewer, "PREVIEW_TTL_SECONDS", 60)
    now = time.time()
    old = tmp_path / ("a" * 32 + ".json")
    fresh = tmp_path / ("b" * 32 + ".json")
    old.write_bytes(b"old")
    fresh.write_bytes(b"fresh")
    for path, offset in ((old, now - 120), (fresh, now - 10)):
        stamp = offset
        import os
        os.utime(path, (stamp, stamp))

    viewer.cleanup_expired(now=now)

    assert not old.exists()
    assert fresh.exists()


def test_stream_chunks_stops_at_display_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(viewer, "PREVIEW_DIR", tmp_path)
    monkeypatch.setattr(viewer, "MAX_DISPLAY_BYTES", 1000)
    path = tmp_path / ("c" * 32 + ".json")
    path.write_bytes(b"x" * 5000)

    body = b"".join(viewer._stream_chunks(path, 5000))

    assert body.startswith(b"x" * 1000)
    assert b"displayed first 1,000 of 5,000 bytes" in body
    assert len(body) < 5000


def test_viewer_page_and_stream_route(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    monkeypatch.setattr(viewer, "PREVIEW_DIR", tmp_path)
    preview_id = "d" * 32
    raw = b'{"time":1,"states":[]}'
    (tmp_path / f"{preview_id}.json").write_bytes(raw)

    app = FastAPI()
    app.include_router(viewer.setup_opensky_viewer_routes(app))
    client = TestClient(app)

    page = client.get(f"{viewer.OPENSKY_VIEWER_ROUTE_PREFIX}/{preview_id}")
    assert page.status_code == 200
    assert "__PREVIEW_ID__" not in page.text
    assert "/__opensky_viewer__/stream/" in page.text
    assert f"const id = '{preview_id}'" in page.text

    stream = client.get(f"{viewer.OPENSKY_VIEWER_ROUTE_PREFIX}/stream/{preview_id}")
    assert stream.status_code == 200
    assert stream.content == raw
    assert stream.headers["cache-control"] == "no-store"

    head = client.head(f"{viewer.OPENSKY_VIEWER_ROUTE_PREFIX}/stream/{preview_id}")
    assert head.status_code == 200
    assert head.content == b""
    assert head.headers["content-length"] == str(len(raw))

    missing = client.get(f"{viewer.OPENSKY_VIEWER_ROUTE_PREFIX}/stream/{'e' * 32}")
    assert missing.status_code == 404
