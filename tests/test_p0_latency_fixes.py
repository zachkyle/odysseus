"""Regression checks for the P0 latency and compatibility fixes."""

import re
from pathlib import Path


ROUTES_DIR = Path("routes")
STATIC_JS_DIR = Path("static/js")


def test_sse_helper_sets_anti_buffering_headers():
    from routes.sse_headers import sse_headers

    assert sse_headers() == {
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
    }
    assert sse_headers({"X-Odysseus-Run-Id": "run-1"}) == {
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
        "X-Odysseus-Run-Id": "run-1",
    }


def test_all_route_sse_streams_send_anti_buffering_headers():
    for path in ROUTES_DIR.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        for match in re.finditer(r'media_type=["\']text/event-stream["\']', source):
            start = max(0, match.start() - 300)
            end = min(len(source), match.end() + 300)
            window = source[start:end]
            assert "sse_headers" in window or "X-Accel-Buffering" in window, (
                f"missing anti-buffering headers near {path}:{match.start()}"
            )


def test_chat_stream_uses_idle_and_total_timers():
    chat = (STATIC_JS_DIR / "chat.js").read_text(encoding="utf-8")
    assert "const IDLE_TIMEOUT_MS = 60000;" in chat
    assert "totalTimeoutId = setTimeout(_onStreamTimeout, timeoutMs);" in chat
    assert "timeoutId = setTimeout(_onStreamTimeout, IDLE_TIMEOUT_MS);" in chat
    assert "_armIdleTimeout();" in chat.split("await reader.read();", 1)[1]
    assert "String(body?.status || '') !== 'streaming'" in chat


def test_research_polling_backs_off():
    jobs = (STATIC_JS_DIR / "backgroundToolJobs.js").read_text(encoding="utf-8")
    assert "setInterval(tick, 3000)" not in jobs
    assert "let pollMs = 10000;" in jobs
    assert "const MAX_POLL_MS = 15000;" in jobs
    assert "['delivered', 'discarded'].includes(j.status)" in jobs


def test_static_ui_has_no_csp_blocked_inline_handlers():
    document = (STATIC_JS_DIR / "document.js").read_text(encoding="utf-8")
    assert 'onpointerdown="window.odysseusEmailSendIntent' not in document
    assert 'onmousedown="window.odysseusEmailSendIntent' not in document
    assert 'onclick="window.odysseusEmailSendIntent' not in document
    assert "pane.querySelector('#doc-email-send-btn')" in document
    assert "window.odysseusEmailSendIntent?.(event);" in document

    renderer = (STATIC_JS_DIR / "chatRenderer.js").read_text(encoding="utf-8")
    assert 'onclick="window.toggleSources' not in renderer
    assert "classList.contains('sources-header')" in renderer
    assert "window.toggleSources(el.dataset.sourcesId);" in renderer
