import json

import pytest

from src.agent_tools.web_tools import YouTubeTool


@pytest.mark.asyncio
async def test_caption_success_skips_audio_fallback(monkeypatch):
    import services.youtube.youtube_handler as handler

    async def captions(url, video_id, max_retries=3):
        return {
            "success": True,
            "video_id": video_id,
            "language": "en",
            "segments": [{"timestamp": "00:01", "text": "from captions"}],
            "transcript": "from captions",
        }

    async def unexpected(*args, **kwargs):
        pytest.fail("audio fallback must not run when captions exist")

    monkeypatch.setattr(handler, "extract_transcript_async", captions)
    monkeypatch.setattr(YouTubeTool, "_audio_transcript_fallback", unexpected)
    result = await YouTubeTool().execute(
        json.dumps({"action": "transcript", "video_id": "abcdefghijk"}), {})
    assert result["exit_code"] == 0
    assert "from captions" in result["output"]


@pytest.mark.asyncio
async def test_caption_failure_returns_audio_fallback(monkeypatch):
    import services.youtube.youtube_handler as handler

    async def captions(url, video_id, max_retries=3):
        return {"success": False, "error": "no caption track"}

    async def fallback(self, url, video_id, ctx):
        return {"output": "audio fixture", "exit_code": 0, "untrusted_content": True}

    monkeypatch.setattr(handler, "extract_transcript_async", captions)
    monkeypatch.setattr(YouTubeTool, "_audio_transcript_fallback", fallback)
    result = await YouTubeTool().execute(
        json.dumps({"action": "transcript", "video_id": "abcdefghijk"}), {})
    assert result["output"] == "audio fixture"


@pytest.mark.asyncio
async def test_caption_failure_without_fallback_keeps_error(monkeypatch):
    import services.youtube.youtube_handler as handler

    async def captions(url, video_id, max_retries=3):
        return {"success": False, "error": "no caption track"}

    async def no_fallback(self, url, video_id, ctx):
        return None

    monkeypatch.setattr(handler, "extract_transcript_async", captions)
    monkeypatch.setattr(YouTubeTool, "_audio_transcript_fallback", no_fallback)
    result = await YouTubeTool().execute(
        json.dumps({"action": "transcript", "video_id": "abcdefghijk"}), {})
    assert result["exit_code"] == 1
    assert "no caption track" in result["error"]


@pytest.mark.asyncio
async def test_audio_fallback_downloads_transcribes_and_cleans_up(monkeypatch, tmp_path):
    monkeypatch.setattr("src.tool_execution.get_active_workspace", lambda: str(tmp_path))
    monkeypatch.setenv("ODYSSEUS_YOUTUBE_STT_MODEL", "base")
    seen = {}

    async def metadata(self, url, timeout=30):
        return {"success": True, "data": {"duration": 60}}

    async def download(self, url, target_dir):
        audio = target_dir / "audio.webm"
        audio.write_bytes(b"fixture audio")
        seen["dir"] = target_dir
        return audio, ""

    monkeypatch.setattr(YouTubeTool, "_ytdlp_json", metadata)
    monkeypatch.setattr(YouTubeTool, "_download_youtube_audio", download)

    from src.agent_tools.media_tools import TranscribeMediaTool

    async def transcribe(self, content, ctx):
        seen["args"] = json.loads(content)
        return {"exit_code": 0, "transcript": "hello world", "language": "en", "model": "base"}

    monkeypatch.setattr(TranscribeMediaTool, "execute", transcribe)
    result = await YouTubeTool()._audio_transcript_fallback(
        "https://www.youtube.com/watch?v=abcdefghijk", "abcdefghijk", {})
    assert result["exit_code"] == 0
    assert "hello world" in result["output"]
    assert seen["args"]["path"].endswith("audio.webm")
    assert "end" not in seen["args"]
    assert not seen["dir"].exists()


@pytest.mark.asyncio
async def test_audio_fallback_caps_long_videos(monkeypatch, tmp_path):
    monkeypatch.setattr("src.tool_execution.get_active_workspace", lambda: str(tmp_path))
    monkeypatch.setenv("ODYSSEUS_YOUTUBE_STT_MODEL", "base")
    seen = {}

    async def metadata(self, url, timeout=30):
        return {"success": True, "data": {"duration": 7200}}

    async def download(self, url, target_dir):
        audio = target_dir / "audio.webm"
        audio.write_bytes(b"fixture audio")
        return audio, ""

    monkeypatch.setattr(YouTubeTool, "_ytdlp_json", metadata)
    monkeypatch.setattr(YouTubeTool, "_download_youtube_audio", download)

    from src.agent_tools.media_tools import TranscribeMediaTool

    async def transcribe(self, content, ctx):
        seen["args"] = json.loads(content)
        return {"exit_code": 0, "transcript": "partial", "language": "en", "model": "base"}

    monkeypatch.setattr(TranscribeMediaTool, "execute", transcribe)
    result = await YouTubeTool()._audio_transcript_fallback(
        "https://www.youtube.com/watch?v=abcdefghijk", "abcdefghijk", {})
    assert result["exit_code"] == 0
    assert seen["args"]["end"] == YouTubeTool._STT_MAX_SECONDS
    assert "Scope: first 30 minutes" in result["output"]


@pytest.mark.asyncio
async def test_audio_fallback_reports_download_failure(monkeypatch, tmp_path):
    monkeypatch.setattr("src.tool_execution.get_active_workspace", lambda: str(tmp_path))

    async def metadata(self, url, timeout=30):
        return {"success": False, "error": "metadata unavailable"}

    async def download(self, url, target_dir):
        return None, "network blocked"

    monkeypatch.setattr(YouTubeTool, "_ytdlp_json", metadata)
    monkeypatch.setattr(YouTubeTool, "_download_youtube_audio", download)
    result = await YouTubeTool()._audio_transcript_fallback(
        "https://www.youtube.com/watch?v=abcdefghijk", "abcdefghijk", {})
    assert result["exit_code"] == 1
    assert "network blocked" in result["error"]


@pytest.mark.asyncio
async def test_audio_fallback_skipped_without_workspace(monkeypatch):
    monkeypatch.setattr("src.tool_execution.get_active_workspace", lambda: None)

    async def unexpected(*args, **kwargs):
        pytest.fail("fallback must not download without a workspace")

    monkeypatch.setattr(YouTubeTool, "_download_youtube_audio", unexpected)
    assert await YouTubeTool()._audio_transcript_fallback(
        "https://www.youtube.com/watch?v=abcdefghijk", "abcdefghijk", {}) is None


@pytest.mark.asyncio
async def test_audio_fallback_honours_disable_switch(monkeypatch, tmp_path):
    monkeypatch.setattr("src.tool_execution.get_active_workspace", lambda: str(tmp_path))
    monkeypatch.setenv("ODYSSEUS_YOUTUBE_STT_FALLBACK", "0")

    async def unexpected(*args, **kwargs):
        pytest.fail("fallback must not download when disabled")

    monkeypatch.setattr(YouTubeTool, "_download_youtube_audio", unexpected)
    assert await YouTubeTool()._audio_transcript_fallback(
        "https://www.youtube.com/watch?v=abcdefghijk", "abcdefghijk", {}) is None


def test_local_stt_model_path_is_confined(monkeypatch, tmp_path):
    import src.constants as constants
    from src.agent_tools.media_tools import _local_stt_model_path

    root = tmp_path / "huggingface"
    model = root / "pinned-model"
    model.mkdir(parents=True)
    (model / "model.bin").write_bytes(b"fixture")
    monkeypatch.setattr(constants, "DATA_DIR", str(tmp_path))
    assert _local_stt_model_path(str(model)) == str(model.resolve())

    outside = tmp_path.parent / "outside-stt-model"
    outside.mkdir(exist_ok=True)
    (outside / "model.bin").write_bytes(b"fixture")
    assert _local_stt_model_path(str(outside)) is None
    assert _local_stt_model_path("small") is None
