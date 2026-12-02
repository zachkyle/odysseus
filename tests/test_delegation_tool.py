"""Tool-level tests for delegate_task. No process is started."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from src.agent_tools import TOOL_HANDLERS
from src.agent_tools import delegation_tools
from src.agent_tools.delegation_tools import DelegateTaskTool
from src.external_agents.opencode_runtime import _parse_events
from src.external_agents.types import DelegationResult


def _run(coro):
    return asyncio.run(coro)


def test_handler_is_registered():
    assert "delegate_task" in TOOL_HANDLERS


def test_bad_json_returns_error_not_exception():
    out = _run(DelegateTaskTool().execute("not json", {}))
    assert out["exit_code"] == 1
    assert out["error_code"] == "invalid_arguments"
    assert "delegate_task" in out["error"]


def test_json_array_returns_error():
    out = _run(DelegateTaskTool().execute("[]", {}))
    assert out["exit_code"] == 1
    assert out["error_code"] == "invalid_arguments"


def test_policy_error_is_wrapped(monkeypatch):
    def boom(req):
        from src.external_agents.types import DelegationError

        raise DelegationError("invalid_workdir", "outside the allowlist")

    monkeypatch.setattr(delegation_tools, "run_delegation", boom)
    payload = json.dumps(
        {
            "runtime": "opencode",
            "task": "read the routing table",
            "workdir": "/etc",
            "mode": "read_only",
        }
    )
    out = _run(DelegateTaskTool().execute(payload, {}))
    assert out["exit_code"] == 1
    assert out["error_code"] == "invalid_workdir"


def test_success_envelope_is_plain_text(monkeypatch):
    captured = {}

    def fake(req):
        captured["req"] = req
        return DelegationResult(
            ok=True,
            runtime="opencode",
            session_id="ses_test123",
            summary="The search provider falls back in src/search/core.py.",
            duration_ms=1234,
            log_path="/tmp/x.ndjson",
            commands=[{"tool": "read", "status": "completed", "title": "read"}],
            files_changed=[],
            exit_code=0,
            raw_events=4,
        )

    monkeypatch.setattr(delegation_tools, "run_delegation", fake)
    payload = json.dumps(
        {
            "runtime": "opencode",
            "task": "find the fallback order",
            "workdir": str(Path(__file__).resolve().parents[1]),
            "mode": "read_only",
            "timeout_s": 90,
        }
    )
    out = _run(DelegateTaskTool().execute(payload, {}))
    assert out["exit_code"] == 0
    assert "ok: true" in out["output"]
    assert "ses_test123" in out["output"]
    assert "files_changed: none" in out["output"]
    assert out["delegation"]["ok"] is True
    assert captured["req"].timeout_s == 90
    assert captured["req"].mode == "read_only"


def test_timeout_is_clamped(monkeypatch):
    captured = {}

    def fake(req):
        captured["req"] = req
        return DelegationResult(ok=True, runtime="opencode", summary="done", exit_code=0)

    monkeypatch.setattr(delegation_tools, "run_delegation", fake)
    payload = json.dumps(
        {
            "runtime": "opencode",
            "task": "x",
            "workdir": str(Path(__file__).resolve().parents[1]),
            "mode": "read_only",
            "timeout_s": 99999,
        }
    )
    _run(DelegateTaskTool().execute(payload, {}))
    assert captured["req"].timeout_s == 1800


def test_parse_events_extracts_text_tools_and_session():
    lines = [
        json.dumps(
            {
                "type": "step_start",
                "sessionID": "ses_abc",
                "part": {"type": "step-start"},
            }
        ),
        json.dumps(
            {
                "type": "tool_use",
                "sessionID": "ses_abc",
                "part": {
                    "tool": "read",
                    "state": {"status": "completed", "title": "read"},
                },
            }
        ),
        json.dumps(
            {
                "type": "text",
                "sessionID": "ses_abc",
                "part": {"text": "hello"},
            }
        ),
        json.dumps(
            {
                "type": "step_finish",
                "sessionID": "ses_abc",
                "part": {"reason": "stop", "cost": 0, "tokens": {"input": 10, "output": 2}},
            }
        ),
        "not json at all",
    ]
    parsed = _parse_events("\n".join(lines))
    assert parsed["session_id"] == "ses_abc"
    assert parsed["text"] == "hello"
    assert parsed["tools"][0]["tool"] == "read"
    assert parsed["finished_reason"] == "stop"
    assert parsed["tokens_in"] == 10
    assert parsed["events"] >= 4


def test_parse_events_reports_error_event():
    lines = [
        json.dumps(
            {
                "type": "error",
                "sessionID": "ses_x",
                "part": {"error": {"message": "model not found"}},
            }
        )
    ]
    parsed = _parse_events("\n".join(lines))
    assert parsed["errors"] == ["model not found"]
