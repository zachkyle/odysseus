"""Read job listings from public job-board feeds. Search only, no sign-in.

Greenhouse, Lever and Ashby publish each employer's open jobs as JSON for
anyone to read. This finds which board a careers page uses and lists its jobs.
"""
from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, urljoin, urlparse

import httpx

FEEDS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
}
_TOKEN = r"([A-Za-z0-9][A-Za-z0-9_.-]{0,79})"
_LINKS = (
    ("greenhouse", re.compile(r"boards-api\.greenhouse\.io/v1/boards/" + _TOKEN, re.I)),
    ("greenhouse", re.compile(r"greenhouse\.io/embed/job_board(?:/js)?\?(?:[^\"'\s<>]*?&(?:amp;)?)?for=" + _TOKEN, re.I)),
    ("greenhouse", re.compile(r"(?:job-)?boards(?:\.eu)?\.greenhouse\.io/(?!embed\b|v1\b)" + _TOKEN, re.I)),
    ("lever", re.compile(r"api\.lever\.co/v0/postings/" + _TOKEN, re.I)),
    ("lever", re.compile(r"jobs\.lever\.co/" + _TOKEN, re.I)),
    ("ashby", re.compile(r"api\.ashbyhq\.com/posting-api/job-board/" + _TOKEN, re.I)),
    ("ashby", re.compile(r"jobs\.ashbyhq\.com/" + _TOKEN, re.I)),
)
_SECOND_LEVEL = {"co", "com", "org", "net", "gov", "edu", "ac"}
_MAX_PAGE_BYTES = 3_000_000


def find_board(text: str) -> Optional[Tuple[str, str]]:
    """Return (provider, token) for the first job-board link in a URL or page."""
    for provider, pattern in _LINKS:
        match = pattern.search(text or "")
        if match:
            return provider, match[1].rstrip(".")
    return None


def company_token(url: str) -> Optional[str]:
    """The company part of a web address: https://jobs.acme.co.uk -> acme."""
    parts = [p for p in (urlparse(url).hostname or "").lower().split(".") if p]
    if len(parts) < 2:
        return None
    return parts[-3] if len(parts) > 2 and parts[-2] in _SECOND_LEVEL else parts[-2]


async def _is_public(url: str) -> bool:
    """Only fetch ordinary public web pages, never addresses inside the lab."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    try:
        found = await asyncio.get_running_loop().getaddrinfo(
            parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError:
        return False
    return bool(found) and all(ipaddress.ip_address(a[4][0].split("%")[0]).is_global for a in found)


async def _page(http: httpx.AsyncClient, url: str) -> str:
    for _ in range(6):
        if not await _is_public(url):
            return ""
        async with http.stream("GET", url) as response:
            if response.is_redirect:
                url = urljoin(url, response.headers.get("location", ""))
                continue
            if response.status_code != 200:
                return url
            body = b""
            async for chunk in response.aiter_bytes():
                body += chunk
                if len(body) > _MAX_PAGE_BYTES:
                    break
            return url + "\n" + body.decode("utf-8", "replace")
    return ""


def _day(value: Any) -> Optional[str]:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, timezone.utc).strftime("%Y-%m-%d")
    return str(value)[:10] if value else None


def normalize(provider: str, body: Any) -> List[Dict[str, Any]]:
    jobs = []
    if provider == "lever":
        for j in body if isinstance(body, list) else []:
            c = j.get("categories") or {}
            places = c.get("allLocations") or [c.get("location")]
            jobs.append({"title": j.get("text"), "url": j.get("hostedUrl"),
                         "location": "; ".join(p for p in places if p),
                         "team": c.get("team") or c.get("department"), "posted": _day(j.get("createdAt")),
                         "remote": j.get("workplaceType") == "remote"})
    elif provider == "ashby":
        for j in (body or {}).get("jobs") or []:
            if j.get("isListed") is False:
                continue
            places = [j.get("location")] + [s.get("location") for s in j.get("secondaryLocations") or []]
            jobs.append({"title": j.get("title"), "url": j.get("jobUrl"),
                         "location": "; ".join(p for p in places if p),
                         "team": j.get("team") or j.get("department"), "posted": _day(j.get("publishedAt")),
                         "remote": bool(j.get("isRemote"))})
    else:
        for j in (body or {}).get("jobs") or []:
            jobs.append({"title": j.get("title"), "url": j.get("absolute_url"),
                         "location": (j.get("location") or {}).get("name") or "", "team": None,
                         "posted": _day(j.get("first_published") or j.get("updated_at")), "remote": False})
    for j in jobs:
        j["title"] = (j["title"] or "").strip()
        j["remote"] = j["remote"] or "remote" in j["location"].lower()
    return [j for j in jobs if j["title"] and j["url"]]


def _has(text: str, words: List[str]) -> bool:
    """Match whole words, so 'intern' does not match 'internal'."""
    return any(re.search(r"(?<!\w)" + re.escape(w.strip().lower()) + r"(?!\w)", text) for w in words if w.strip())


def matches(job: Dict[str, Any], keywords: List[str], locations: List[str]) -> bool:
    if keywords and not _has(("%s %s" % (job["title"], job["team"] or "")).lower(), keywords):
        return False
    if locations and not _has((job["location"] + (" remote" if job["remote"] else "")).lower(), locations):
        return False
    return True


async def _feed(http: httpx.AsyncClient, provider: str, token: str) -> Optional[List[Dict[str, Any]]]:
    response = await http.get(FEEDS[provider].format(quote(token, safe="")))
    if response.status_code != 200:
        return None
    try:
        return normalize(provider, response.json())
    except (ValueError, AttributeError, TypeError):
        return None


async def search(company_url: str, keywords: List[str], locations: List[str],
                 limit: int = 50, client: Optional[httpx.AsyncClient] = None) -> Optional[Dict[str, Any]]:
    """List matching jobs, or return None when no public feed is found."""
    http = client or httpx.AsyncClient(timeout=20, headers={"User-Agent": "Odysseus-JobSearch/1.0"})
    try:
        guessed = False
        board = find_board(company_url)
        if board is None:
            try:
                board = find_board(await _page(http, company_url))
            except httpx.HTTPError:
                board = None
        jobs = await _feed(http, *board) if board else None
        if jobs is None:
            token = company_token(company_url)
            for provider in FEEDS if token else ():
                jobs = await _feed(http, provider, token)
                if jobs:
                    board, guessed = (provider, token), True
                    break
        if not board or jobs is None or (guessed and not jobs):
            return None
        seen, found = set(), []
        for job in jobs:
            if job["url"] not in seen and matches(job, keywords, locations):
                seen.add(job["url"])
                found.append(job)
        found.sort(key=lambda j: j["posted"] or "", reverse=True)
        result = {"company_url": company_url, "source": "%s public feed" % board[0], "board": board[1],
                  "open_jobs": len(jobs), "jobs_found": len(found), "jobs": found[:max(1, limit)]}
        if guessed:
            result["note"] = ("The careers page did not name its job board. This board was matched by the "
                              "company's web address, so check that it is the right company.")
        return result
    except httpx.HTTPError:
        return None
    finally:
        if client is None:
            await http.aclose()
