"""Policy tests for external-agent delegation.

These tests never start a process. They only exercise the argument gate and
the environment scrubber.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from src.external_agents import policy
from src.external_agents.types import DelegationError, DelegationRequest


def _req(**over: object) -> DelegationRequest:
    base = dict(
        runtime="opencode",
        task="map how the search provider chooses a fallback",
        workdir=str(Path(__file__).resolve().parents[1]),
        mode="read_only",
        timeout_s=600,
    )
    base.update(over)
    return DelegationRequest(**base)  # type: ignore[arg-type]


def test_allowlist_includes_the_repo():
    roots = [str(p) for p in policy.allowed_workdirs()]
    assert any(r.endswith("/odysseus") for r in roots), roots


def test_valid_request_returns_resolved_path():
    workdir = policy.validate_request(_req())
    assert workdir.is_absolute()
    assert workdir.is_dir()


def test_relative_workdir_is_rejected():
    with pytest.raises(DelegationError) as exc:
        policy.validate_request(_req(workdir="odysseus"))
    assert exc.value.code == "invalid_workdir"


def test_tmp_workdir_is_rejected():
    with pytest.raises(DelegationError) as exc:
        policy.validate_request(_req(workdir="/tmp"))
    assert exc.value.code == "invalid_workdir"


def test_outside_allowlist_is_rejected():
    with pytest.raises(DelegationError) as exc:
        policy.validate_request(_req(workdir="/etc"))
    assert exc.value.code == "invalid_workdir"
    assert "allowlist" in exc.value.message


def test_missing_workdir_is_rejected():
    with pytest.raises(DelegationError) as exc:
        policy.validate_request(_req(workdir="/home/opc/does-not-exist-xyz"))
    assert exc.value.code == "invalid_workdir"


def test_write_mode_is_refused_until_confirmation_exists():
    with pytest.raises(DelegationError) as exc:
        policy.validate_request(_req(mode="write"))
    assert exc.value.code == "unsupported_mode"


def test_unknown_runtime_is_refused():
    with pytest.raises(DelegationError) as exc:
        policy.validate_request(_req(runtime="openclaw"))
    assert exc.value.code == "unsupported_runtime"


def test_empty_task_is_refused():
    with pytest.raises(DelegationError) as exc:
        policy.validate_request(_req(task="   "))
    assert exc.value.code == "invalid_arguments"


def test_long_task_is_refused():
    with pytest.raises(DelegationError) as exc:
        policy.validate_request(_req(task="x" * (policy.MAX_TASK_CHARS + 1)))
    assert exc.value.code == "invalid_arguments"


@pytest.mark.parametrize("timeout_s", [1, 29, 1801, 10_000])
def test_timeout_outside_bounds_is_refused(timeout_s):
    with pytest.raises(DelegationError) as exc:
        policy.validate_request(_req(timeout_s=timeout_s))
    assert exc.value.code == "invalid_arguments"


def test_secret_paths_finds_env_file(tmp_path):
    (tmp_path / ".env").write_text("TOKEN=1\n", encoding="utf-8")
    found = [p.name for p in policy.secret_paths(tmp_path)]
    assert ".env" in found


def test_scrubbed_env_drops_provider_keys(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-should-not-pass")
    monkeypatch.setenv("MY_SERVICE_TOKEN", "abc")
    monkeypatch.setenv("PLAIN_SETTING", "keep-me")
    env = policy.scrubbed_env()
    assert "OPENROUTER_API_KEY" not in env
    assert "MY_SERVICE_TOKEN" not in env
    assert env.get("ODYSSEUS_DELEGATION") == "1"
    assert "PATH" in env


def test_sandbox_masks_secret_file(tmp_path):
    """build_sandbox must name the secret file as a bind of /dev/null."""

    (tmp_path / ".env").write_text("X=1\n", encoding="utf-8")
    argv = policy.build_sandbox(tmp_path, "read_only")
    if argv is None:
        pytest.skip("bubblewrap not installed")
    joined = " ".join(argv)
    assert "ro-bind / /" in joined
    assert str(tmp_path / ".env") in joined


def test_sandbox_is_none_for_write_mode(tmp_path):
    assert policy.build_sandbox(tmp_path, "write") is None
