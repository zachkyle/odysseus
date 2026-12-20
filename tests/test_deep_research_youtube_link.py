import asyncio
import json

from src.deep_research import DeepResearcher, FINAL_REPORT_PROMPT
from src.research_navigator import ResearchNavigator, ResearchPage

URL = "https://www.youtube.com/watch?v=abcdefghijk"


class _NoFetchNavigator(ResearchNavigator):
    def __init__(self):
        super().__init__()
        self.fetch_called = False

    async def fetch(self, url: str, *, timeout: int = 10, max_bytes: int | None = None) -> ResearchPage:
        self.fetch_called = True
        return ResearchPage(url=url, success=False, error="YouTube must not be fetched as a page")


def _researcher(nav: ResearchNavigator) -> DeepResearcher:
    researcher = DeepResearcher.__new__(DeepResearcher)
    researcher.max_content_chars = 15000
    researcher.extraction_timeout = 30
    researcher.search_provider_override = None
    researcher.navigator = nav
    researcher.urls_fetched = set()
    researcher.analyzed_urls = []
    researcher._progress = None
    return researcher


def _patch_transcript(monkeypatch, result: dict):
    import services.youtube.youtube_handler as handler

    async def fake(url, video_id, max_retries=3):
        return result

    monkeypatch.setattr(handler, "extract_transcript_async", fake)
    monkeypatch.setattr(handler, "init_youtube", lambda: None)


def test_youtube_url_is_read_as_transcript_and_keeps_watch_link(monkeypatch):
    nav = _NoFetchNavigator()
    researcher = _researcher(nav)
    _patch_transcript(monkeypatch, {"success": True, "transcript": "The video explains widgets."})
    seen = {}

    async def fake_llm(messages, **kwargs):
        seen["content"] = messages[1]["content"]
        return json.dumps({
            "rational": "relevant video",
            "summary": "Explains widgets.",
            "evidence": "Widgets are explained.",
        })

    researcher._llm = fake_llm
    finding = asyncio.run(researcher._fetch_and_extract(
        URL, "How do widgets work?", "Widgets explained"))

    assert nav.fetch_called is False
    assert "Watch link: " + URL in seen["content"]
    assert "The video explains widgets." in seen["content"]
    assert finding["url"] == URL
    assert finding["retrieval"] == "youtube"
    assert finding["title"] == "Widgets explained"


def test_youtube_without_transcript_still_offers_watch_link(monkeypatch):
    nav = _NoFetchNavigator()
    researcher = _researcher(nav)
    _patch_transcript(monkeypatch, {"success": False, "error": "blocked"})
    seen = {}

    async def fake_llm(messages, **kwargs):
        seen["content"] = messages[1]["content"]
        return json.dumps({
            "rational": "title only",
            "summary": "The title is relevant.",
            "evidence": "Only the title is known.",
        })

    researcher._llm = fake_llm
    finding = asyncio.run(researcher._fetch_and_extract(URL, "widgets", "Widgets explained"))

    assert nav.fetch_called is False
    assert "Watch link: " + URL in seen["content"]
    assert "No transcript" in seen["content"]
    assert finding["url"] == URL


def test_report_prompt_asks_for_video_links():
    assert "Videos to watch" in FINAL_REPORT_PROMPT
