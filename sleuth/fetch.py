"""Fetch a URL and reduce the HTML to readable plain text, standard library only."""
from __future__ import annotations

import re
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser

_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Sleuth/0.1"
_SKIP = {"script", "style", "noscript", "template", "svg", "nav", "footer", "form"}
_BLOCK = {"p", "div", "section", "article", "li", "br", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}


@dataclass
class Page:
    url: str
    title: str
    text: str


class _Extractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.title = ""
        self._skip_depth = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self._skip_depth += 1
        elif tag == "title":
            self._in_title = True
        elif tag in _BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP and self._skip_depth:
            self._skip_depth -= 1
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._skip_depth:
            return
        if self._in_title:
            self.title += data
        else:
            self.parts.append(data)


def html_to_text(page_html: str) -> tuple[str, str]:
    parser = _Extractor()
    parser.feed(page_html)
    text = "".join(parser.parts)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n\s*", "\n\n", text)
    lines = [line.strip() for line in text.splitlines()]
    text = "\n".join(line for line in lines if line)
    return parser.title.strip(), text.strip()


def fetch_page(url: str, timeout: int = 20, max_chars: int = 60_000) -> Page | None:
    request = urllib.request.Request(url, headers={"User-Agent": _UA})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            content_type = resp.headers.get("Content-Type", "")
            if "html" not in content_type and "text" not in content_type:
                return None
            raw = resp.read(2_000_000).decode("utf-8", "ignore")
            final_url = resp.geturl()
    except Exception:
        return None

    title, text = html_to_text(raw)
    if len(text) < 200:
        return None
    return Page(url=final_url, title=title or final_url, text=text[:max_chars])
