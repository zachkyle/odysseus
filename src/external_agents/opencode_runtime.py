"""OpenCode runtime adapter.

Runs ``opencode run`` headless, parses its JSON event stream, and returns a
structured result. Read-only runs execute inside a bubblewrap sandbox that
mounts the whole filesystem read-only, so a write attempt fails in the kernel
rather than in a prompt.

Why ``--standalone``: the normal client talks to a long-lived background
service. That service is outside the sandbox and would do the file work
unconfined. A private server started inside the sandbox keeps the work inside.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .policy import (
    build_sandbox,
    changed_files,
    git_status,
    sandbox_available,
    scrubbed_env,
)
from .types import DelegationError, DelegationRequest, DelegationResult

_LOG_DIR = Path(__file__).resolve().parents[2] / "data" / "delegations"
_MAX_STDOUT_BYTES = 32 * 1024 * 1024
_MAX_STDERR_TAIL = 4096
_MAX_EVENTS = 20000

# Keep the answer in English so the summary reads the same whatever locale
# the model picked up from its own config.
_PREAMBLE = (
    "You are running as a delegated agent inside a read-only sandbox. "
    "Do not try to install anything. Do not edit files. "
    "Report your findings in English, in at most 40 lines.\n\nTask:\n"
)


def _find_binary() -> Optional[str]:
    """Return the OpenCode executable, preferring the real binary.

    The ``opencode`` wrapper waits for the shared background service. That
    service is outside the sandbox, so read-only runs must use the real
    binary with ``--standalone``.
    """

    home = Path(os.path.expanduser("~"))
    real = home / ".opencode" / "bin" / "opencode.real"
    if real.is_file() and os.access(real, os.X_OK):
        return str(real)
    found = shutil.which("opencode")
    return found


def _now_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S")


def _write_log(name: str, lines: List[str]) -> Optional[str]:
    try:
        _LOG_DIR.mkdir(parents=True, exist_ok=True)
        path = _LOG_DIR / name
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return str(path)
    except OSError:
        return None


def _kill_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.kill()
        except OSError:
            pass


def _parse_events(stdout: str) -> Dict[str, Any]:
    """Turn the NDJSON event stream into plain fields."""

    session_id: Optional[str] = None
    text_chunks: List[str] = []
    tools: List[Dict[str, str]] = []
    errors: List[str] = []
    cost = 0.0
    tokens_in = 0
    tokens_out = 0
    events = 0
    finished_reason: Optional[str] = None

    for raw in stdout.splitlines():
        line = raw.strip()
        if not line or not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        events += 1
        if events > _MAX_EVENTS:
            break
        if not isinstance(event, dict):
            continue

        if not session_id:
            sid = event.get("sessionID")
            if isinstance(sid, str) and sid.startswith("ses_"):
                session_id = sid

        kind = event.get("type")
        part = event.get("part") if isinstance(event.get("part"), dict) else {}

        if kind == "text":
            chunk = part.get("text")
            if isinstance(chunk, str) and chunk.strip():
                text_chunks.append(chunk.strip())
        elif kind == "tool_use":
            state = part.get("state") if isinstance(part.get("state"), dict) else {}
            tools.append(
                {
                    "tool": str(part.get("tool") or "unknown"),
                    "status": str(state.get("status") or "unknown"),
                    "title": str(state.get("title") or "")[:200],
                }
            )
        elif kind == "error":
            err = part.get("error") or event.get("error")
            if isinstance(err, dict):
                err = err.get("message") or err.get("name")
            if err:
                errors.append(str(err)[:500])
        elif kind == "step_finish":
            try:
                cost += float(part.get("cost") or 0)
            except (TypeError, ValueError):
                pass
            token_info = part.get("tokens") if isinstance(part.get("tokens"), dict) else {}
            try:
                tokens_in += int(token_info.get("input") or 0)
                tokens_out += int(token_info.get("output") or 0)
            except (TypeError, ValueError):
                pass
            reason = part.get("reason")
            if isinstance(reason, str):
                finished_reason = reason

    return {
        "session_id": session_id,
        "text": "\n".join(text_chunks).strip(),
        "tools": tools,
        "errors": errors,
        "cost": cost,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "events": events,
        "finished_reason": finished_reason,
    }


class OpenCodeRuntime:
    """Read-only delegation through the OpenCode CLI."""

    name = "opencode"

    def available(self) -> Tuple[bool, str]:
        binary = _find_binary()
        if not binary:
            return False, "opencode CLI not found"
        if not sandbox_available():
            return False, "bubblewrap (bwrap) not found; read-only runs need it"
        return True, binary

    def build_argv(self, req: DelegationRequest, workdir: Path) -> List[str]:
        binary = _find_binary()
        if not binary:
            raise DelegationError("runtime_missing", "opencode CLI not found")

        argv: List[str] = [
            binary,
            "run",
            "--format",
            "json",
            "--archived",
            "--standalone",
        ]
        if req.session:
            argv += ["--session", req.session]
        if req.model:
            argv += ["--model", req.model]
        if req.mode == "read_only":
            sandbox = build_sandbox(workdir, req.mode)
            if sandbox is None:
                raise DelegationError(
                    "sandbox_unavailable",
                    "read-only mode needs bubblewrap; it is not available",
                )
            argv = sandbox + argv
        argv.append(_PREAMBLE + req.task.strip())
        return argv

    def run(self, req: DelegationRequest) -> DelegationResult:
        workdir = Path(req.workdir).expanduser().resolve(strict=True)
        ok, detail = self.available()
        if not ok:
            raise DelegationError(
                "runtime_missing" if "not found" in detail else "sandbox_unavailable",
                detail,
            )

        argv = self.build_argv(req, workdir)

        before = git_status(workdir)
        started = time.monotonic()
        stamp = _now_stamp()

        proc = subprocess.Popen(
            argv,
            cwd=str(workdir),
            env=scrubbed_env(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
            text=True,
            errors="replace",
        )

        timed_out = False
        try:
            stdout, stderr = proc.communicate(timeout=req.timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_group(proc)
            try:
                stdout, stderr = proc.communicate(timeout=20)
            except subprocess.TimeoutExpired:
                stdout, stderr = "", ""

        duration_ms = int((time.monotonic() - started) * 1000)
        stdout = (stdout or "")[:_MAX_STDOUT_BYTES]
        stderr_tail = (stderr or "")[-_MAX_STDERR_TAIL:]

        parsed = _parse_events(stdout)

        after = git_status(workdir)
        changes = changed_files(before, after)

        log_name = f"{stamp}-{req.runtime}-{proc.pid}.ndjson"
        log_path = _write_log(log_name, [stdout] if stdout else [])

        result = DelegationResult(
            ok=False,
            runtime=req.runtime,
            session_id=parsed["session_id"],
            summary=parsed["text"],
            duration_ms=duration_ms,
            log_path=log_path,
            commands=parsed["tools"],
            files_changed=changes,
            exit_code=proc.returncode,
            raw_events=parsed["events"],
        )

        if timed_out:
            result.error_code = "timeout"
            result.error = f"run exceeded {req.timeout_s}s; process group killed"
        elif req.mode == "read_only" and changes:
            result.error_code = "read_only_violation"
            result.error = (
                f"read-only run changed {len(changes)} file(s) in {workdir}"
            )
        elif parsed["errors"]:
            result.error_code = "non_zero_exit"
            result.error = "; ".join(parsed["errors"])[:1000]
        elif proc.returncode not in (0, None):
            result.error_code = "non_zero_exit"
            result.error = stderr_tail.strip()[:1000] or f"exit code {proc.returncode}"
        elif not parsed["text"] and not parsed["tools"]:
            result.error_code = "no_result"
            result.error = "the runtime returned no text and no tool calls"
        else:
            result.ok = True

        if not result.ok:
            tail = stderr_tail.strip()
            if tail and tail not in (result.error or ""):
                result.error = f"{result.error or 'run failed'}\nstderr: {tail[:1500]}"

        return result
