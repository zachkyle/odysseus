"""Job listings come from public feeds, filtered, without a browser."""
import asyncio

import httpx
import pytest

from mcp_servers import job_feeds as jf

GREENHOUSE = {"jobs": [
    {"title": "Internal Auditor", "absolute_url": "https://x/1", "location": {"name": "New York"}, "updated_at": "2026-12-01T00:00:00Z"},
    {"title": "Consultant, Strategy", "absolute_url": "https://x/2", "location": {"name": "Remote - US"}, "updated_at": "2026-12-10T00:00:00Z"},
]}


@pytest.mark.parametrize("text,expected", [
    ("https://boards.greenhouse.io/acme/jobs/123", ("greenhouse", "acme")),
    ("https://job-boards.greenhouse.io/acme", ("greenhouse", "acme")),
    ('<script src="https://boards.greenhouse.io/embed/job_board/js?for=acme"></script>', ("greenhouse", "acme")),
    ("https://jobs.lever.co/acme/abc", ("lever", "acme")),
    ("https://jobs.ashbyhq.com/acme", ("ashby", "acme")),
    ("https://acme.com/careers", None),
])
def test_find_board(text, expected):
    assert jf.find_board(text) == expected


def test_company_token():
    assert jf.company_token("https://careers.acme.com/jobs") == "acme"
    assert jf.company_token("https://jobs.acme.co.uk") == "acme"


def test_normalize_lever_and_ashby():
    lever = jf.normalize("lever", [{"text": "Analyst", "hostedUrl": "https://l/1", "createdAt": 1765324800000,
                                    "categories": {"location": "Pittsburgh", "team": "Ops"}}])
    assert lever[0]["location"] == "Pittsburgh" and lever[0]["posted"] == "2025-12-10"
    ashby = jf.normalize("ashby", {"jobs": [
        {"title": "Analyst", "jobUrl": "https://a/1", "location": "NYC", "isRemote": True, "publishedAt": "2026-12-01"},
        {"title": "Hidden", "jobUrl": "https://a/2", "isListed": False}]})
    assert [j["title"] for j in ashby] == ["Analyst"] and ashby[0]["remote"]


def _run(url, routes, **kw):
    def handler(request):
        for part, reply in routes.items():
            if part in str(request.url):
                return reply
        return httpx.Response(404)

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await jf.search(url, kw.get("keywords", []), kw.get("locations", []), client=http)
    return asyncio.run(go())


def test_filters_match_whole_words_and_newest_first():
    routes = {"/boards/acme/jobs": httpx.Response(200, json=GREENHOUSE)}
    url = "https://boards.greenhouse.io/acme"
    assert [j["title"] for j in _run(url, routes)["jobs"]] == ["Consultant, Strategy", "Internal Auditor"]
    assert _run(url, routes, keywords=["intern"])["jobs_found"] == 0
    assert _run(url, routes, keywords=["consultant"], locations=["Remote"])["jobs_found"] == 1


def test_guessed_board_is_flagged(monkeypatch):
    async def page(http, url):
        return "<html>no board here</html>"
    monkeypatch.setattr(jf, "_page", page)
    result = _run("https://acme.com/careers", {"/boards/acme/jobs": httpx.Response(200, json=GREENHOUSE)})
    assert "check that it is the right company" in result["note"]


def test_no_feed_returns_none(monkeypatch):
    async def page(http, url):
        return ""
    monkeypatch.setattr(jf, "_page", page)
    assert _run("https://acme.com/careers", {}) is None


def test_private_addresses_are_never_fetched():
    async def go():
        return [await jf._is_public(u) for u in
                ("http://127.0.0.1:7011/", "http://100.64.149.32/", "http://192.168.1.1/", "file:///etc/passwd")]
    assert asyncio.run(go()) == [False] * 4
