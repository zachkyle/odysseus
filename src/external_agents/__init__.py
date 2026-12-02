"""External-agent delegation.

Public entry point: :func:`run_delegation`. The agent tool calls this and
never learns which CLI it used.

Only read-only runs are implemented today. Write mode is refused on purpose
until the confirmation flow exists.
"""

from __future__ import annotations

from .types import (
    ALLOWED_MODES,
    ALLOWED_RUNTIMES,
    DelegationError,
    DelegationRequest,
    DelegationResult,
)

__all__ = [
    "ALLOWED_MODES",
    "ALLOWED_RUNTIMES",
    "DelegationError",
    "DelegationRequest",
    "DelegationResult",
    "run_delegation",
]


def run_delegation(req: DelegationRequest) -> DelegationResult:
    """Validate the request and dispatch it to the runtime adapter."""

    from .policy import validate_request

    validate_request(req)

    if req.runtime == "opencode":
        from .opencode_runtime import OpenCodeRuntime

        return OpenCodeRuntime().run(req)

    raise DelegationError("unsupported_runtime", f"runtime not wired: {req.runtime}")
