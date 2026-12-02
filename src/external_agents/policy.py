"""Policy for external-agent delegation.

The policy is enforced here, in code. The prompt never decides safety.

Rules:
1. The workdir must resolve inside an allowlist. Symlink escapes are rejected.
2. A read-only run gets a read-only sandbox (bubblewrap) when it is available.
3. Secret files inside the workdir are masked.
4. The child environment is scrubbed of credentials.
5. A read-only run that changes the worktree is reported as a violation.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .types import (
    ALLOWED_MODES,
    ALLOWED_RUNTIMES,
    DelegationError,
    DelegationRequest,
)

# Default roots. An operator can extend this with a colon-separated env list.
DEFAULT_WORKDIRS: Tuple[str, ...] = (
    "/home/opc/odysseus-workspace",
    "/home/opc/odysseus",
)

# Files inside a workdir that must never be readable by a delegated runtime.
SECRET_FILES: Tuple[str, ...] = (
    ".env",
    ".env.local",
    ".env.production",
    ".env.development",
    ".env.test",
    ".git-credentials",
    ".netrc",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
)

SECRET_DIRS: Tuple[str, ...] = (
    ".ssh",
    ".aws",
    ".gnupg",
    ".config/gcloud",
    "Secrets",
    "secrets",
)

# The runtime needs these writable to keep sessions and cache. They stay
# outside the workdir, so a read-only run cannot edit the project.
_WRITABLE_RUNTIME_DIRS: Tuple[str, ...] = (
    ".local/state/opencode",
    ".local/share/opencode",
    ".cache/opencode",
)

_ENV_DROP = re.compile(
    r"(?i)(api[_-]?key|secret|token|password|passwd|credential|private[_-]?key|"
    r"access[_-]?key|session[_-]?key)"
)

_ENV_KEEP = {
    "PATH",
    "HOME",
    "LANG",
    "LANGUAGE",
    "LC_ALL",
    "LC_CTYPE",
    "TERM",
    "TMPDIR",
    "SHELL",
    "USER",
    "LOGNAME",
    "XDG_CONFIG_HOME",
    "XDG_DATA_HOME",
    "XDG_STATE_HOME",
    "XDG_CACHE_HOME",
    "TZ",
}


def allowed_workdirs() -> List[Path]:
    """Return the resolved allowlist. Missing roots are skipped."""

    raw = os.getenv("ODYSSEUS_DELEGATION_WORKDIRS", "").strip()
    candidates = [p for p in raw.split(":") if p.strip()] if raw else list(DEFAULT_WORKDIRS)
    roots: List[Path] = []
    for item in candidates:
        try:
            root = Path(item).expanduser().resolve(strict=True)
        except OSError:
            continue
        if root.is_dir():
            roots.append(root)
    return roots


def resolve_workdir(raw: str) -> Path:
    """Resolve and validate a workdir against the allowlist."""

    text = str(raw or "").strip()
    if not text:
        raise DelegationError("invalid_workdir", "workdir is required")
    path = Path(text).expanduser()
    if not path.is_absolute():
        raise DelegationError("invalid_workdir", "workdir must be an absolute path")
    try:
        path = path.resolve(strict=True)
    except OSError as exc:
        raise DelegationError("invalid_workdir", f"workdir does not exist: {text}") from exc
    if not path.is_dir():
        raise DelegationError("invalid_workdir", f"workdir is not a directory: {text}")

    roots = allowed_workdirs()
    if not roots:
        raise DelegationError(
            "invalid_workdir",
            "no delegation workdir allowlist is available on this host",
        )
    for root in roots:
        if path == root or root in path.parents:
            return path
    shown = ", ".join(str(r) for r in roots)
    raise DelegationError(
        "invalid_workdir",
        f"workdir {path} is outside the allowlist: {shown}",
    )


def secret_paths(workdir: Path) -> List[Path]:
    """Return existing secret files and directories inside ``workdir``."""

    found: List[Path] = []
    for name in SECRET_FILES:
        for candidate in workdir.glob(name):
            if candidate.exists() and candidate.is_file() and candidate not in found:
                found.append(candidate)
    for name in SECRET_DIRS:
        candidate = workdir / name
        if candidate.exists() and candidate not in found:
            found.append(candidate)
    return found


def scrubbed_env() -> Dict[str, str]:
    """Return the child environment without credentials."""

    env: Dict[str, str] = {}
    for key, value in os.environ.items():
        if key in _ENV_KEEP:
            env[key] = value
            continue
        if key.startswith(("OPENCODE_", "XDG_")):
            if not _ENV_DROP.search(key):
                env[key] = value
            continue
        if _ENV_DROP.search(key):
            continue
        # Drop obvious app-internal secrets and provider keys.
        if key.startswith(("ANTHROPIC_", "OPENAI_", "OPENROUTER_", "GITHUB_", "GH_", "AWS_")):
            if any(word in key.upper() for word in ("KEY", "TOKEN", "SECRET", "PASSWORD")):
                continue
    env["ODYSSEUS_DELEGATION"] = "1"
    env.setdefault("PATH", os.defpath or "/usr/local/bin:/usr/bin:/bin")
    env.setdefault("LANG", "C.UTF-8")
    env.setdefault("TERM", "xterm-256color")
    return env


def sandbox_available() -> bool:
    return shutil.which("bwrap") is not None


def _mask_file() -> str:
    """Return the path of a 0-byte file used to mask secret files.

    A regular empty file reads as empty instead of as a character device, so
    the delegated agent does not spend turns investigating the device node.
    """

    candidates = [
        Path(__file__).resolve().parents[2] / "data" / "delegations",
        Path(os.getenv("TMPDIR", "/tmp")),
    ]
    for folder in candidates:
        try:
            folder.mkdir(parents=True, exist_ok=True)
            mask = folder / ".empty-mask"
            if not mask.exists():
                mask.write_bytes(b"")
            return str(mask)
        except OSError:
            continue
    return "/dev/null"


def build_sandbox(workdir: Path, mode: str) -> Optional[List[str]]:
    """Return a bubblewrap prefix that makes the workdir read-only.

    Returns ``None`` when bubblewrap is missing. The caller must then decide
    whether to proceed. Read-only mode refuses to proceed without a sandbox.
    """

    bwrap = shutil.which("bwrap")
    if not bwrap:
        return None
    if mode != "read_only":
        return None

    argv = [
        bwrap,
        "--die-with-parent",
        "--new-session",
        "--ro-bind", "/", "/",
        "--dev", "/dev",
        "--proc", "/proc",
        "--tmpfs", "/dev/shm",
    ]

    # Keep the runtime's own state writable so sessions survive between calls.
    home = Path(os.path.expanduser("~"))
    for relative in _WRITABLE_RUNTIME_DIRS:
        target = home / relative
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError:
            continue
        if target.is_dir():
            argv += ["--bind", str(target), str(target)]

    # A shared temp dir is needed by build tools.
    if Path("/tmp").is_dir():
        argv += ["--bind", "/tmp", "/tmp"]

    # Mask secret files, and hide secret directories.
    mask = _mask_file()
    for item in secret_paths(workdir):
        if item.is_dir():
            argv += ["--tmpfs", str(item)]
        else:
            argv += ["--ro-bind", mask, str(item)]

    argv += ["--"]
    return argv


# Roots that the sandbox mounts writable for build tools. A workdir inside
# one of these would silently lose its read-only protection.
_WRITABLE_ROOTS: Tuple[str, ...] = ("/tmp",)

MAX_TASK_CHARS = 8000
MIN_TIMEOUT_S = 30
MAX_TIMEOUT_S = 1800


def validate_request(req: DelegationRequest) -> Path:
    """Check every field of a request before a process starts.

    Returns the resolved workdir. Raises :class:`DelegationError` on any
    violation. This runs in-process, so a bad request never spawns a child.
    """

    if req.runtime not in ALLOWED_RUNTIMES:
        raise DelegationError(
            "unsupported_runtime",
            f"runtime {req.runtime!r} is not wired; allowed: {', '.join(ALLOWED_RUNTIMES)}",
        )
    if req.mode not in ALLOWED_MODES:
        raise DelegationError(
            "unsupported_mode",
            f"mode {req.mode!r} is not supported; allowed: {', '.join(ALLOWED_MODES)}",
        )
    if req.mode != "read_only":
        # Write mode needs the confirmation flow, which does not exist yet.
        raise DelegationError(
            "unsupported_mode",
            "write mode is not enabled yet; only read_only runs are allowed",
        )

    task = (req.task or "").strip()
    if not task:
        raise DelegationError("invalid_arguments", "task is required")
    if len(task) > MAX_TASK_CHARS:
        raise DelegationError(
            "invalid_arguments",
            f"task is too long ({len(task)} chars, limit {MAX_TASK_CHARS})",
        )

    if not isinstance(req.timeout_s, int) or not (
        MIN_TIMEOUT_S <= req.timeout_s <= MAX_TIMEOUT_S
    ):
        raise DelegationError(
            "invalid_arguments",
            f"timeout_s must be an integer between {MIN_TIMEOUT_S} and {MAX_TIMEOUT_S}",
        )

    workdir = resolve_workdir(req.workdir)
    for root_text in _WRITABLE_ROOTS:
        try:
            root = Path(root_text).resolve(strict=True)
        except OSError:
            continue
        if workdir == root or root in workdir.parents:
            raise DelegationError(
                "invalid_workdir",
                f"workdir {workdir} is inside {root}, which the sandbox mounts writable",
            )
    return workdir


def git_status(workdir: Path) -> Optional[str]:
    """Return porcelain status, or ``None`` when the dir is not a git repo."""

    try:
        proc = subprocess.run(
            ["git", "-C", str(workdir), "status", "--porcelain"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout


def changed_files(before: Optional[str], after: Optional[str]) -> List[Dict[str, str]]:
    """Diff two porcelain snapshots into a small change list."""

    if before is None or after is None:
        return []
    before_set = {line for line in before.splitlines() if line.strip()}
    after_set = {line for line in after.splitlines() if line.strip()}
    added = sorted(after_set - before_set)
    removed = sorted(before_set - after_set)
    changes: List[Dict[str, str]] = []
    for line in added:
        path = line[3:].strip() if len(line) > 3 else line.strip()
        changes.append({"path": path, "status": line[:2].strip() or "modified"})
    for line in removed:
        path = line[3:].strip() if len(line) > 3 else line.strip()
        changes.append({"path": path, "status": "reverted"})
    return changes[:100]
