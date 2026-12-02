"""Shared headers for Server-Sent Events responses."""

from typing import Dict, Optional


def sse_headers(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Return anti-buffering headers for an SSE response.

    ``extra`` is merged last so callers can override a default when needed.
    """
    headers = {
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
    }
    if extra:
        headers.update(extra)
    return headers
