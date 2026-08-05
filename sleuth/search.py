"""Web search backends. DuckDuckGo needs no API key and is the default."""
from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass

from .config import Settings

_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Sleuth/0.1"


@dataclass
class Hit:
    title: str
    url: str
    snippet: str


def web_search(query: str, k: int, settings: Settings) -> list[Hit]:
    backend = settings.search_backend
    if backend == "tavily":
        return _tavily(query, k)
    if backend == "serper":
        return _serper(query, k)
    return _duckduckgo(query, k)


def _get(url: str, data: bytes | None = None, headers: dict | None = None, timeout: int = 20) -> str:
    request = urllib.request.Request(url, data=data, headers={"User-Agent": _UA, **(headers or {})})
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "ignore")


def _duckduckgo(query: str, k: int) -> list[Hit]:
    body = urllib.parse.urlencode({"q": query}).encode()
    try:
        page = _get("https://html.duckduckgo.com/html/", data=body)
    except Exception:
        return []
    return _parse_ddg(page)[:k]


def _parse_ddg(page: str) -> list[Hit]:
    anchors = re.findall(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', page, re.S)
    snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', page, re.S)
    hits: list[Hit] = []
    for i, (url, title) in enumerate(anchors):
        snippet = snippets[i] if i < len(snippets) else ""
        hits.append(Hit(_clean(title), _unwrap(url), _clean(snippet)))
    return hits


def _unwrap(url: str) -> str:
    """DuckDuckGo sometimes wraps links as /l/?uddg=<encoded>. Return the real target."""
    if "uddg=" in url:
        query = urllib.parse.urlparse(url).query
        target = urllib.parse.parse_qs(query).get("uddg", [""])[0]
        if target:
            return target
    return "https:" + url if url.startswith("//") else url


def _clean(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def _tavily(query: str, k: int) -> list[Hit]:
    import os

    payload = json.dumps(
        {"api_key": os.environ["TAVILY_API_KEY"], "query": query, "max_results": k}
    ).encode()
    try:
        raw = _get(
            "https://api.tavily.com/search",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
    except Exception:
        return []
    results = json.loads(raw).get("results", [])
    return [Hit(r.get("title", ""), r.get("url", ""), r.get("content", "")) for r in results[:k]]


def _serper(query: str, k: int) -> list[Hit]:
    import os

    payload = json.dumps({"q": query, "num": k}).encode()
    headers = {"X-API-KEY": os.environ["SERPER_API_KEY"], "Content-Type": "application/json"}
    try:
        raw = _get("https://google.serper.dev/search", data=payload, headers=headers)
    except Exception:
        return []
    results = json.loads(raw).get("organic", [])
    return [Hit(r.get("title", ""), r.get("link", ""), r.get("snippet", "")) for r in results[:k]]
