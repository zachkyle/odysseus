"""Shared types for external-agent delegation.

One request shape and one result shape. Runtimes (OpenCode, Claude, ...)
implement the same interface so the agent tool never learns runtime details.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

# Runtimes wired today. Add a name here only after its adapter exists.
ALLOWED_RUNTIMES = ("opencode",)

# Read-only is the default. Write mode is deliberately not implemented yet.
ALLOWED_MODES = ("read_only", "write")

ERROR_CODES = (
    "invalid_arguments",
    "invalid_workdir",
    "unsupported_runtime",
    "unsupported_mode",
    "runtime_missing",
    "sandbox_unavailable",
    "timeout",
    "non_zero_exit",
    "read_only_violation",
    "no_result",
    "internal_error",
)


class DelegationError(Exception):
    """A policy or runtime failure that maps to one stable error code."""

    def __init__(self, code: str, message: str):
        if code not in ERROR_CODES:
            code = "internal_error"
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class DelegationRequest:
    runtime: str
    task: str
    workdir: str
    mode: str = "read_only"
    session: Optional[str] = None
    model: Optional[str] = None
    timeout_s: int = 600


@dataclass
class DelegationResult:
    ok: bool
    runtime: str
    session_id: Optional[str] = None
    summary: str = ""
    error: Optional[str] = None
    error_code: Optional[str] = None
    duration_ms: int = 0
    log_path: Optional[str] = None
    commands: List[Dict[str, Any]] = field(default_factory=list)
    files_changed: List[Dict[str, Any]] = field(default_factory=list)
    exit_code: Optional[int] = None
    raw_events: int = 0

    def to_tool_result(self) -> Dict[str, Any]:
        """Return the canonical ``{"output", "exit_code"}`` tool envelope.

        The model sees only ``output``. Extra keys stay available to the
        route layer and the audit log.
        """

        lines = [
            f"runtime: {self.runtime}",
            f"ok: {'true' if self.ok else 'false'}",
        ]
        if self.session_id:
            lines.append(f"session: {self.session_id}")
        if self.exit_code is not None:
            lines.append(f"exit_code: {self.exit_code}")
        if self.duration_ms:
            lines.append(f"duration_ms: {self.duration_ms}")
        if self.error_code:
            lines.append(f"error_code: {self.error_code}")
        if self.error:
            lines.append(f"error: {self.error}")

        if self.files_changed:
            lines.append("files_changed:")
            for item in self.files_changed[:50]:
                lines.append(f"  {item.get('path')} ({item.get('status')})")
        else:
            lines.append("files_changed: none")

        lines.append("summary:")
        lines.append((self.summary or "(no text output)").strip()[:8000])
        if self.log_path:
            lines.append(f"log: {self.log_path}")

        return {
            "output": "\n".join(lines),
            "exit_code": 0 if self.ok else (self.exit_code if self.exit_code not in (0, None) else 1),
            "delegation": {
                "ok": self.ok,
                "runtime": self.runtime,
                "session_id": self.session_id,
                "error_code": self.error_code,
                "error": self.error,
                "duration_ms": self.duration_ms,
                "files_changed": self.files_changed,
                "log_path": self.log_path,
            },
        }
