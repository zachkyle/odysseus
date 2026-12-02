"""Regression checks for the P1 and P2 stability fixes."""

from pathlib import Path


ROOT = Path(".")


def test_youtube_transcript_fetch_runs_in_worker_thread():
    source = (ROOT / "services/youtube/youtube_handler.py").read_text(encoding="utf-8")
    assert "def _fetch_transcript_sync(video_id: str):" in source
    assert "return list(api.fetch(video_id))" in source
    assert "await asyncio.to_thread(_fetch_transcript_sync, video_id)" in source
    extract = source.split("async def extract_transcript_async(", 1)[1].split(
        "\n\nasync def ", 1
    )[0]
    assert "api.fetch(video_id)" not in extract


def test_group_chat_live_renders_are_throttled():
    source = (ROOT / "static/js/group.js").read_text(encoding="utf-8")
    stream = source.split("async function _streamToHolder(", 1)[1].split(
        "\n// ── State Persistence", 1
    )[0]
    assert "const _RENDER_THROTTLE_MS = 80;" in stream
    assert "const _scheduleLiveRender = () => {" in stream
    assert stream.count("_scheduleLiveRender();") == 2
    assert "_clearLiveRender();" in stream.split("// Final render with footer", 1)[1]
    assert "_clearLiveRender();" in stream.split("} catch (e) {", 1)[1].split(
        "// Final render with footer", 1
    )[0]
    assert stream.count("bodyEl.innerHTML = markdownModule.processWithThinking(") == 2
    assert stream.count("_reappendExtras();") == 2
    assert "_appendExtra(toolDiv);" in stream
    assert "_appendExtra(outDiv);" in stream
    assert "_appendExtra(img);" in stream


def test_model_picker_search_is_debounced():
    source = (ROOT / "static/js/modelPicker.js").read_text(encoding="utf-8")
    assert "const _onSearchInput = uiModule.debounce(" in source
    assert "search.addEventListener('input', _onSearchInput);" in source
    assert "}, 120);" in source


def test_chat_stream_sends_early_sse_prelude_and_run_id():
    source = (ROOT / "routes/chat_routes.py").read_text(encoding="utf-8")
    wrapper = source.split("async def _early_chat_stream(", 1)[1].split(
        "async def chat_stream(request: Request)", 1
    )[0]
    assert '@router.post("/api/chat_stream")' in source
    assert "async def chat_stream(request: Request)" in source
    assert wrapper.index("await request.body()") < wrapper.index("async def _prelude")
    assert 'yield ": connected\\n\\n"' in source
    assert 'prepared.headers.get("X-Odysseus-Run-Id")' in source
    assert 'json.dumps({"type": "run_id", "run_id": run_id})' in source
    assert '"type": "error"' in wrapper
    assert '"error": "Chat preparation failed. Details are in the server log."' in wrapper
    assert "str(e)" not in wrapper


def test_chat_frontend_handles_in_band_run_id():
    source = (ROOT / "static/js/chat.js").read_text(encoding="utf-8")
    assert "json.type === 'run_id'" in source
    assert "_rememberStreamRunId(streamSessionId, json.run_id, streamGeneration);" in source


def test_chat_idle_timer_waits_for_meaningful_stream_event():
    source = (ROOT / "static/js/chat.js").read_text(encoding="utf-8")
    assert "const DEFAULT_TIMEOUT_MS = 180000;" in source
    setup = source.split("const _onStreamTimeout = () => {", 1)[1]
    setup = setup.split("const box = el('chat-history');", 1)[0]
    assert "totalTimeoutId = setTimeout(_onStreamTimeout, timeoutMs);" in setup
    assert "_armIdleTimeout();" not in setup
    condition = source.split("} else if (json.delta", 1)[1].split(") {", 1)[0]
    for metadata_event in ("agent_prep", "tool_approval_resolved", "tool_start"):
        assert metadata_event not in condition
    assert "const _isMetadataOnlyEvent =" in source
    meaningful = source.split("} else if (json.delta", 1)[1]
    meaningful = meaningful.split("clearFirstTokenWaitTimers();", 1)[0]
    assert "_armIdleTimeout();" in meaningful


def test_provider_streams_have_first_event_watchdogs():
    source = (ROOT / "src/llm_core.py").read_text(encoding="utf-8")
    assert "async def _iter_stream_lines_with_first_event_watchdog(" in source
    assert "raise httpx.ReadTimeout(\"upstream emitted no first stream event\")" in source
    assert source.count("_iter_stream_lines_with_first_event_watchdog(\n") == 3
    assert "_ollama_first_event_predicate" in source

    preview = (ROOT / "src/clean_agent_preview.py").read_text(encoding="utf-8")
    assert "def _preview_first_event_predicate(" in preview
    assert "async def preview_lines_until_finish(" in preview
    assert "first_event_budget=_preview_first_budget" in preview


def test_retry_delay_has_bounded_jitter():
    from src.retry_backoff import jittered_delay

    low = jittered_delay(1, 1.0, rng=lambda: 0.0)
    high = jittered_delay(1, 1.0, rng=lambda: 1.0)
    assert low == 0.75
    assert high == 1.25
    capped = jittered_delay(10, 1.0, cap=4.0, rng=lambda: 1.0)
    assert capped == 4.0


def test_retry_sites_use_jitter():
    llm_core = (ROOT / "src/llm_core.py").read_text(encoding="utf-8")
    assert "from src.retry_backoff import jittered_delay" in llm_core
    assert "asyncio.sleep(_retry_backoff_delay(attempt))" in llm_core

    model_routes = (ROOT / "routes/model_routes.py").read_text(encoding="utf-8")
    assert "st[\"failure_jitter\"] = _random.random()" in model_routes
    assert 'jitter=float(state.get("failure_jitter", 0.5) or 0.5)' in model_routes

    background = (ROOT / "static/js/backgroundToolJobs.js").read_text(encoding="utf-8")
    assert "jitterFn = () => Math.random()" in background
    assert "pollMs + jitterFn() * 1000" in background
    assert "void tick();\n  schedule();" in background

    sessions = (ROOT / "routes/session_routes.py").read_text(encoding="utf-8")
    assert "time.sleep(jittered_delay(1, delays[attempt], jitter=0.25))" in sessions


def test_searxng_calls_share_one_search_budget():
    constants = (ROOT / "src/constants.py").read_text(encoding="utf-8")
    assert 'SEARCH_TOTAL_BUDGET = float(os.getenv("ODYSSEUS_SEARCH_TOTAL_BUDGET", "30")' in constants

    budget = (ROOT / "services/search/budget.py").read_text(encoding="utf-8")
    assert "_search_deadline: ContextVar[Optional[float]]" in budget
    assert "def remaining_search_time(default_timeout: float)" in budget
    assert "Other search providers keep their own transport timeouts." in budget

    core = (ROOT / "services/search/core.py").read_text(encoding="utf-8")
    assert "from .budget import search_budget" in core
    assert "with search_budget():" in core
    assert "SearXNG calls share one wall-clock deadline" in core

    providers = (ROOT / "services/search/providers.py").read_text(encoding="utf-8")
    assert "from .budget import remaining_search_time, search_budget_exhausted" in providers
    assert "timeout = remaining_search_time(15)" in providers
    assert "timeout = remaining_search_time(10)" in providers
    assert "if search_budget_exhausted():" in providers


def test_dependency_pins_keep_mcp_v1_compatibility_guard():
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    lines = {
        line.split("#", 1)[0].strip().replace(" ", "")
        for line in requirements.splitlines()
    }
    assert "mcp==1.30.0" in lines
    assert "mcp<2" in lines
    assert "python-dateutil==2.9.0.post0" in lines
    assert "certifi==2026.10.23" in lines

    optional = (ROOT / "requirements-optional.txt").read_text(encoding="utf-8")
    optional_lines = {
        line.split("#", 1)[0].strip().replace(" ", "")
        for line in optional.splitlines()
    }
    assert "rapidocr==3.9.2" in optional_lines
    assert "rapidocr" not in optional_lines


def test_shared_llm_http_client_closes_on_shutdown():
    llm_core = (ROOT / "src/llm_core.py").read_text(encoding="utf-8")
    assert "async def close_http_client()" in llm_core
    assert "await client.aclose()" in llm_core

    app_source = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "from src.llm_core import close_http_client" in app_source
    assert "await close_http_client()" in app_source
