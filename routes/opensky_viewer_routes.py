"""Read-only streaming viewer for staged OpenSky preview responses.

The OpenSky MCP tool writes one raw public response to a random file under
/app/data/opensky_previews. This route streams that file to a separate viewer
host. The chat keeps only the preview ID, metadata and a small sample.
"""
from __future__ import annotations

import html
import os
import re
import time
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse

from core.middleware import OPENSKY_VIEWER_ROUTE_PREFIX

PREVIEW_DIR = Path(os.getenv("OPENSKY_PREVIEW_DIR", "/app/data/opensky_previews"))
PREVIEW_TTL_SECONDS = 1800
MAX_DISPLAY_BYTES = 2_000_000
PREVIEW_ID_RE = re.compile(r"^[0-9a-f]{32}$")


def cleanup_expired(now: float | None = None) -> None:
    """Remove preview files older than the preview window."""
    current = time.time() if now is None else now
    try:
        entries = list(PREVIEW_DIR.glob("*.json"))
    except OSError:
        return
    for path in entries:
        if not PREVIEW_ID_RE.fullmatch(path.stem):
            continue
        try:
            if current - path.stat().st_mtime > PREVIEW_TTL_SECONDS:
                path.unlink(missing_ok=True)
        except OSError:
            pass


def preview_path(preview_id: str) -> Path | None:
    """Return a valid staged preview path, or None."""
    value = str(preview_id or "")
    if not PREVIEW_ID_RE.fullmatch(value):
        return None
    path = PREVIEW_DIR / f"{value}.json"
    try:
        if path.resolve().parent != PREVIEW_DIR.resolve():
            return None
    except OSError:
        return None
    return path


def _stream_chunks(path: Path, size: int):
    remaining = min(size, MAX_DISPLAY_BYTES)
    try:
        with path.open("rb") as handle:
            while remaining > 0:
                chunk = handle.read(min(65_536, remaining))
                if not chunk:
                    break
                yield chunk
                remaining -= len(chunk)
    except OSError:
        return
    if size > MAX_DISPLAY_BYTES:
        note = f"\n... (displayed first {MAX_DISPLAY_BYTES:,} of {size:,} bytes)"
        yield note.encode("utf-8")


_VIEWER_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>OpenSky raw response</title>
<style>
  :root { color-scheme: dark; }
  html, body { margin: 0; height: 100%; background: #050508; color: #d7d7df; }
  body { font: 12px/1.5 "JetBrains Mono", "Courier New", monospace; }
  header {
    display: flex; gap: 12px; align-items: center; justify-content: space-between;
    padding: 7px 10px; border-bottom: 1px solid #26262f; color: #9a9aa8;
    letter-spacing: 0.4px;
  }
  #status { color: #e4c860; }
  #out {
    margin: 0; padding: 10px 12px; white-space: pre-wrap; overflow-wrap: anywhere;
    height: calc(100% - 34px); box-sizing: border-box; overflow: auto;
  }
</style>
</head>
<body>
<header><span>OPENSKY RAW RESPONSE</span><span id="status">streaming…</span></header>
<pre id="out"></pre>
<script>
(function () {
  const out = document.getElementById('out');
  const status = document.getElementById('status');
  const id = '__PREVIEW_ID__';
  let received = 0;

  fetch('/__opensky_viewer__/stream/' + encodeURIComponent(id), { cache: 'no-store' })
    .then(async function (response) {
      status.textContent = 'HTTP ' + response.status;
      if (!response.ok || !response.body) {
        out.textContent = 'Unable to stream preview.';
        return;
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      for (;;) {
        const next = await reader.read();
        if (next.done) break;
        received += next.value.length;
        out.appendChild(document.createTextNode(decoder.decode(next.value, { stream: true })));
        status.textContent = 'HTTP ' + response.status + ' · ' + received.toLocaleString() + ' bytes';
      }
      out.appendChild(document.createTextNode(decoder.decode()));
    })
    .catch(function (error) {
      status.textContent = 'stream failed';
      out.textContent = String(error && error.message ? error.message : error);
    });
})();
</script>
</body>
</html>
"""


def setup_opensky_viewer_routes(app):
    router = APIRouter()

    @router.api_route(
        OPENSKY_VIEWER_ROUTE_PREFIX + "/stream/{preview_id}",
        methods=["GET", "HEAD"],
    )
    async def stream_preview(preview_id: str, request: Request):
        cleanup_expired()
        path = preview_path(preview_id)
        if path is None or not path.is_file():
            return JSONResponse(status_code=404, content={"error": "preview_not_found"})

        try:
            size = path.stat().st_size
        except OSError:
            return JSONResponse(status_code=404, content={"error": "preview_not_found"})

        headers = {
            "Cache-Control": "no-store",
            "Content-Disposition": "inline",
            "X-Content-Type-Options": "nosniff",
        }
        if request.method == "HEAD":
            headers["Content-Length"] = str(size)
            return Response(status_code=200, media_type="application/json", headers=headers)

        return StreamingResponse(
            _stream_chunks(path, size),
            media_type="application/json",
            headers=headers,
        )

    @router.api_route(
        OPENSKY_VIEWER_ROUTE_PREFIX + "/{preview_id}",
        methods=["GET", "HEAD"],
        response_class=HTMLResponse,
    )
    async def preview_page(preview_id: str):
        cleanup_expired()
        path = preview_path(preview_id)
        if path is None or not path.is_file():
            return JSONResponse(status_code=404, content={"error": "preview_not_found"})

        page = _VIEWER_HTML.replace("__PREVIEW_ID__", html.escape(preview_id, quote=True))
        return HTMLResponse(page, headers={"Cache-Control": "no-store"})

    return router
