"""The research loop: plan, gather, reflect, and synthesize a cited report."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from . import prompts
from .config import Settings
from .fetch import Page, fetch_page
from .llm import LLM
from .report import Report, Source
from .search import Hit, web_search


@dataclass
class Finding:
    number: int
    title: str
    url: str
    notes: str


# Injectable seams so tests can run fully offline.
SearchFn = Callable[[str, int, Settings], list[Hit]]
FetchFn = Callable[[str], "Page | None"]


class ResearchAgent:
    def __init__(
        self,
        llm: LLM,
        settings: Settings,
        *,
        depth: int = 2,
        breadth: int = 4,
        max_sources: int = 8,
        on_event: Callable[[str, str], None] | None = None,
        search_fn: SearchFn = web_search,
        fetch_fn: FetchFn | None = None,
    ):
        self.llm = llm
        self.settings = settings
        self.depth = max(1, depth)
        self.breadth = max(1, breadth)
        self.max_sources = max(1, max_sources)
        self.on_event = on_event or (lambda kind, message: None)
        self.search_fn = search_fn
        self.fetch_fn = fetch_fn or (lambda url: fetch_page(url, timeout=settings.timeout))

    def run(self, question: str) -> Report:
        findings: list[Finding] = []
        seen_urls: set[str] = set()
        tried_queries: list[str] = []

        queries = self._plan(question)
        for round_index in range(self.depth):
            if not queries:
                break
            self._emit("round", f"Round {round_index + 1}: {len(queries)} queries")
            for query in queries:
                if len(findings) >= self.max_sources:
                    break
                tried_queries.append(query)
                self._gather(question, query, findings, seen_urls)

            if len(findings) >= self.max_sources or round_index == self.depth - 1:
                break
            queries = self._follow_up(question, findings, tried_queries)

        return self._synthesize(question, findings)

    def _plan(self, question: str) -> list[str]:
        self._emit("plan", "Planning search queries")
        prompt = prompts.PLANNER.format(question=question, breadth=self.breadth)
        try:
            queries = self.llm.chat_json([{"role": "user", "content": prompt}])
        except Exception:
            queries = []
        cleaned = [str(q).strip() for q in queries if str(q).strip()] if isinstance(queries, list) else []
        return cleaned[: self.breadth] or [question]

    def _gather(self, question: str, query: str, findings: list[Finding], seen_urls: set[str]) -> None:
        self._emit("search", query)
        hits = self.search_fn(query, self.breadth, self.settings)
        for hit in hits:
            if len(findings) >= self.max_sources:
                return
            if not hit.url or hit.url in seen_urls:
                continue
            seen_urls.add(hit.url)
            page = self.fetch_fn(hit.url)
            if page is None:
                continue
            self._emit("read", page.title or hit.url)
            notes = self._extract(question, page)
            if notes:
                number = len(findings) + 1
                findings.append(Finding(number, page.title or hit.title, page.url, notes))

    def _extract(self, question: str, page: Page) -> str:
        prompt = prompts.EXTRACT.format(
            question=question, title=page.title, url=page.url, content=page.text
        )
        try:
            notes = self.llm.chat([{"role": "user", "content": prompt}])
        except Exception:
            return ""
        notes = notes.strip()
        if not notes or notes.upper().startswith("NONE"):
            return ""
        return notes

    def _follow_up(self, question: str, findings: list[Finding], tried: list[str]) -> list[str]:
        self._emit("reflect", "Looking for gaps")
        prompt = prompts.FOLLOW_UP.format(
            question=question,
            breadth=self.breadth,
            notes=self._notes_blob(findings),
            tried="\n".join(f"- {q}" for q in tried),
        )
        try:
            queries = self.llm.chat_json([{"role": "user", "content": prompt}])
        except Exception:
            return []
        if not isinstance(queries, list):
            return []
        fresh = [str(q).strip() for q in queries if str(q).strip() and str(q).strip() not in tried]
        return fresh[: self.breadth]

    def _synthesize(self, question: str, findings: list[Finding]) -> Report:
        self._emit("write", "Writing report")
        if not findings:
            body = (
                "No usable sources were found for this question. Try rephrasing it, "
                "widening the search with a larger --breadth, or checking your network connection."
            )
            return Report(question=question, body=body, sources=[])

        prompt = prompts.SYNTHESIZE.format(question=question, findings=self._findings_blob(findings))
        body = self.llm.chat([{"role": "user", "content": prompt}], max_tokens=self.settings.max_tokens)
        sources = [Source(f.number, f.title, f.url) for f in findings]
        return Report(question=question, body=body, sources=sources)

    def _notes_blob(self, findings: list[Finding]) -> str:
        return "\n\n".join(f"- {f.notes}" for f in findings)

    def _findings_blob(self, findings: list[Finding]) -> str:
        blocks = []
        for f in findings:
            blocks.append(f"[{f.number}] {f.title} ({f.url})\n{f.notes}")
        return "\n\n".join(blocks)

    def _emit(self, kind: str, message: str) -> None:
        self.on_event(kind, message)
