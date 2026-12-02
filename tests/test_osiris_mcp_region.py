import importlib.util
import json
from pathlib import Path

SERVER_PATH = Path("/app/data/osint-mcp/server.py")
if not SERVER_PATH.exists():
    SERVER_PATH = Path(__file__).resolve().parents[1] / "data" / "osint-mcp" / "server.py"

_spec = importlib.util.spec_from_file_location("osiris_osint_server", SERVER_PATH)
osiris_server = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(osiris_server)

CALIFORNIA_BBOX = "-124.4,32.5,-114.1,42.0"


def test_fire_region_is_converted_to_bbox(monkeypatch):
    captured = {}

    def fake_fetch(path, params, **kwargs):
        captured["path"] = path
        captured["params"] = params
        captured["truncate"] = kwargs.get("truncate")
        return {
            "ok": True,
            "url": "https://osirisai.live/api/fires?bbox=test",
            "payload": {
                "fires": [
                    {"lat": 34.0, "lng": -118.0},
                    {"lat": 8.79, "lng": -66.979},
                ],
                "total": 2,
            },
        }

    monkeypatch.setattr(osiris_server, "_fetch", fake_fetch)
    output = osiris_server.osiris_feed(kind="fires", days=7, region="California")

    assert captured["path"] == "/api/fires"
    assert captured["truncate"] is False
    assert captured["params"] == {"days": 7, "bbox": CALIFORNIA_BBOX}
    assert output["matched_total"] == 1
    assert output["upstream_total"] == 2
    assert json.loads(output["result"])["fires"] == [{"lat": 34.0, "lng": -118.0}]
    assert output["region_requested"] == "California"
    assert output["region_bbox"] == CALIFORNIA_BBOX


def test_explicit_fire_bbox_wins_over_region(monkeypatch):
    captured = {}

    def fake_fetch(path, params, **kwargs):
        captured["params"] = params
        return {"ok": True}

    monkeypatch.setattr(osiris_server, "_fetch", fake_fetch)
    osiris_server.osiris_feed(
        kind="fires", region="California", bbox="-1,2,3,4"
    )

    assert captured["params"] == {"bbox": "-1,2,3,4"}


def test_invalid_fire_bbox_is_rejected(monkeypatch):
    calls = []

    def fake_fetch(path, params, **kwargs):
        calls.append((path, params))
        return {"ok": True}

    monkeypatch.setattr(osiris_server, "_fetch", fake_fetch)
    output = osiris_server.osiris_feed(kind="fires", bbox="not,a,bbox")

    assert output["ok"] is False
    assert output["error"] == "invalid_bbox"
    assert calls == []


def test_unsupported_fire_region_is_rejected(monkeypatch):
    calls = []

    def fake_fetch(path, params, **kwargs):
        calls.append((path, params))
        return {"ok": True}

    monkeypatch.setattr(osiris_server, "_fetch", fake_fetch)
    output = osiris_server.osiris_feed(kind="fires", region="Atlantis")

    assert output["ok"] is False
    assert output["error"] == "unsupported_fire_region"
    assert calls == []


def test_dashboard_fires_region_is_converted_to_bbox(monkeypatch):
    captured = {}

    def fake_fetch(path, params, **kwargs):
        captured["params"] = params
        return {
            "ok": True,
            "url": "https://osirisai.live/api/fires?bbox=test",
            "payload": {
                "fires": [
                    {"lat": 34.0, "lng": -118.0},
                    {"lat": 8.79, "lng": -66.979},
                ],
                "total": 2,
            },
        }

    monkeypatch.setattr(osiris_server, "_fetch", fake_fetch)
    output = osiris_server.osiris_dashboard_layer(
        layer="fires", region="California", limit=5
    )

    assert captured["params"] == {"bbox": CALIFORNIA_BBOX}
    assert output["ok"] is True
    assert output["region_bbox"] == CALIFORNIA_BBOX
    assert any("filtered fire rows locally" in note for note in output["notes"])
    assert json.loads(output["result"])["fires"] == [{"lat": 34.0, "lng": -118.0}]
