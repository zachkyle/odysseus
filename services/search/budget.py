"""Shared wall-clock budget for SearXNG calls in one user-facing web search.

SearXNG JSON and HTML calls, including retries and fallback, draw from the same
deadline. Other search providers keep their own transport timeouts. Keeping the
ContextVar in a leaf module avoids a circular import between the search core
and the provider implementations.
"""

import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Optional

from src.constants import SEARCH_TOTAL_BUDGET


_search_deadline: ContextVar[Optional[float]] = ContextVar(
    "search_deadline", default=None
)


@contextmanager
def search_budget(seconds: Optional[float] = None):
    """Open one deadline shared by the SearXNG calls in this search."""
    token = _search_deadline.set(
        time.monotonic() + float(seconds if seconds is not None else SEARCH_TOTAL_BUDGET)
    )
    try:
        yield
    finally:
        _search_deadline.reset(token)


def remaining_search_time(default_timeout: float) -> float:
    """Return the smaller of the per-call timeout and the budget left."""
    deadline = _search_deadline.get()
    if deadline is None:
        return float(default_timeout)
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return 0.0
    return min(float(default_timeout), remaining)


def search_budget_exhausted() -> bool:
    deadline = _search_deadline.get()
    return deadline is not None and time.monotonic() >= deadline
