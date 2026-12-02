"""Delegation tool: hand one bounded task to an external coding agent.

Read-only only. The safety rules live in ``src/external_agents/policy.py``;
this module just parses arguments and formats the result for the model.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict

from src.external_agents import DelegationError, DelegationRequest, run_delegation

logger = logging.getLogger(__name__)

_MAX_TIMEOUT_S = 1800


def _parse_args(content: str) -> Dict[str, Any]:
    raw = (content or "").strip()
    if not raw:
        raise DelegationError("invalid_arguments", "delegate_task needs a JSON object")
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise DelegationError(
            "invalid_arguments", f"delegate_task arguments are not valid JSON: {exc}"
        ) from exc
    if not isinstance(parsed, dict):
        raise DelegationError(
            "invalid_arguments", "delegate_task arguments must be a JSON object"
        )
    return parsed


class DelegateTaskTool:
    """Run one read-only task on an external agent runtime."""

    async def execute(self, content: str, ctx: dict) -> dict:
        try:
            args = _parse_args(content)
            runtime = str(args.get("runtime") or "").strip().lower()
            task = str(args.get("task") or "").strip()
            workdir = str(args.get("workdir") or "").strip()
            mode = str(args.get("mode") or "read_only").strip().lower()

            try:
                timeout_s = int(args.get("timeout_s") or 600)
            except (TypeError, ValueError):
                timeout_s = 600
            timeout_s = max(30, min(_MAX_TIMEOUT_S, timeout_s))

            session = args.get("session")
            model = args.get("model")

            request = DelegationRequest(
                runtime=runtime,
                task=task,
                workdir=workdir,
                mode=mode,
                session=str(session).strip() if session else None,
                model=str(model).strip() if model else None,
                timeout_s=timeout_s,
            )
            result = await asyncio.to_thread(run_delegation, request)
            return result.to_tool_result()
        except DelegationError as exc:
            return {
                "error": f"delegate_task failed [{exc.code}]: {exc.message}",
                "exit_code": 1,
                "error_code": exc.code,
            }
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("delegate_task crashed")
            return {
                "error": f"delegate_task crashed: {type(exc).__name__}: {exc}",
                "exit_code": 1,
                "error_code": "internal_error",
            }
