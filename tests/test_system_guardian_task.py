"""Focused checks for the daily System Guardian task and installer."""

from __future__ import annotations

import importlib.util
import sqlite3
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_guardian():
    path = ROOT / "data" / "system_guardian.py"
    spec = importlib.util.spec_from_file_location("system_guardian_under_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_run_clips_long_output(monkeypatch):
    guardian = _load_guardian()

    def fake_run(*args, **kwargs):
        return SimpleNamespace(returncode=0, stdout="x" * 5000, stderr="")

    monkeypatch.setattr(guardian.subprocess, "run", fake_run)
    result = guardian.run(["echo"], max_chars=100)
    assert result["ok"] is True
    assert len(result["stdout"]) < 200
    assert "truncated" in result["stdout"]


def test_idle_check_excludes_other_active_runs(tmp_path, monkeypatch):
    guardian = _load_guardian()
    db_path = tmp_path / "idle.db"
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("CREATE TABLE task_runs (task_id TEXT, status TEXT)")
        conn.execute("INSERT INTO task_runs VALUES ('other-task', 'running')")
        conn.commit()
    finally:
        conn.close()
    monkeypatch.setattr(guardian, "DB_PATH", db_path)

    report = guardian.make_report("audit")
    assert guardian.check_idle(report, guardian.GUARDIAN_TASK_ID) is False
    assert report["idle_check"]["other_active_runs"] == 1
    assert any(item["code"] == "other_tasks_active" for item in report["issues"])

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("DELETE FROM task_runs")
        conn.execute("INSERT INTO task_runs VALUES (?, 'running')", (guardian.GUARDIAN_TASK_ID,))
        conn.commit()
    finally:
        conn.close()
    report = guardian.make_report("audit")
    assert guardian.check_idle(report, guardian.GUARDIAN_TASK_ID) is True
    assert report["idle_check"]["other_active_runs"] == 0


def test_updates_are_approval_only(monkeypatch):
    guardian = _load_guardian()

    def fake_run(cmd, *args, **kwargs):
        stdout = "Linux" if cmd[:1] == ["uname"] else ""
        stderr = "bad GPG signature" if cmd[:1] == ["dnf"] else ""
        return {
            "cmd": " ".join(cmd), "rc": 0 if cmd[:1] == ["uname"] else 1,
            "ok": cmd[:1] == ["uname"], "stdout": stdout, "stderr": stderr,
        }

    monkeypatch.setattr(guardian, "run", fake_run)
    monkeypatch.setattr(guardian.shutil, "which", lambda _name: None)
    report = guardian.make_report("audit")
    guardian.audit_oracle(report)
    assert report["updates"]["oracle_packages"]["status"] == "check_failed"
    assert report["updates"]["oracle_packages"]["application"]["status"] == "approval_required"
    assert report["updates"]["windows"]["status"] == "approval_required"
    assert {item["code"] for item in report["approval_required"]} >= {
        "oracle_updates", "windows_updates"
    }
    assert not any(item["code"] == "updates_applied" for item in report["approval_required"])


def test_conservative_cleanup_keeps_recent_files(tmp_path, monkeypatch):
    guardian = _load_guardian()
    temp_root = tmp_path / "tmp"
    repo = tmp_path / "repo"
    data = tmp_path / "data"
    for path in (temp_root, repo, data):
        path.mkdir()
    preserved = temp_root / "recreate_odysseus_preview.sh"
    old = temp_root / "old.txt"
    recent = temp_root / "recent.log"
    stale_pyc = repo / "stale.pyc"
    for path in (preserved, old, recent, stale_pyc):
        path.write_text("x", encoding="utf-8")
    old_age = time.time() - (15 * 24 * 3600)
    for path in (preserved, old, stale_pyc):
        import os
        os.utime(path, (old_age, old_age))
    monkeypatch.setattr(guardian, "TEMP_ROOT", temp_root)
    monkeypatch.setattr(guardian, "PRESERVE_TEMP", {str(preserved)})
    monkeypatch.setattr(guardian, "REPO", repo)
    monkeypatch.setattr(guardian, "DATA_DIR", data)

    report = guardian.make_report("maintain")
    guardian.safe_cleanup(True, report)
    assert not old.exists()
    assert not stale_pyc.exists()
    assert preserved.exists()
    assert recent.exists()
    assert report["cleanup"]["temp_files_removed"] == 1
    assert report["cleanup"]["pyc_removed"] == 1


def test_installer_uses_fixed_action_not_shell_prompt():
    source = (ROOT / "data" / "install_system_guardian_task.py").read_text(encoding="utf-8")
    assert 'PROMPT = "Run the daily System Guardian maintenance."' in source
    assert 'action="system_guardian"' in source
    assert "parent_authority=MISSING_AUTHORITY" in source
    assert '"05:00"' in source and 'TZ_NAME = "America/New_York"' in source
    assert "ssh -i" not in source
    assert guardian_task_id() in source


def guardian_task_id() -> str:
    guardian = _load_guardian()
    return guardian.GUARDIAN_TASK_ID


def test_action_registry_policy_and_authority():
    from src.agent_runtime.authority import (
        MISSING_AUTHORITY, restore_task_authority, seal_task_authority, task_operation,
    )
    from src.builtin_actions import BUILTIN_ACTIONS, BUILTIN_ACTION_INFO
    from src.task_action_policy import ADMIN_ONLY_TASK_ACTIONS

    assert "system_guardian" in BUILTIN_ACTIONS
    assert "system_guardian" in BUILTIN_ACTION_INFO
    assert "system_guardian" in ADMIN_ONLY_TASK_ACTIONS

    prompt = "Run the daily System Guardian maintenance."
    snapshot = seal_task_authority(
        prompt, "action", "system_guardian", owner="admin", parent_authority=MISSING_AUTHORITY
    )
    authority = restore_task_authority(
        snapshot, prompt, "action", "system_guardian", owner="admin"
    )
    operation = task_operation("action", "system_guardian", prompt)
    assert authority.permits(operation)


@pytest.mark.asyncio
async def test_system_guardian_action_rejects_non_admin(monkeypatch):
    from src import builtin_actions

    monkeypatch.setattr(
        "src.task_action_policy.owner_has_admin_task_privileges", lambda _owner: False
    )
    output, ok = await builtin_actions.action_system_guardian(owner="alice")
    assert ok is False
    assert "requires admin owner" in output
