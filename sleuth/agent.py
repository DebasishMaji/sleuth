"""The research loop: plan, gather, reflect, and synthesize a cited report."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from urllib.parse import urlsplit

from . import prompts
from .config import Settings
from .evidence import ExtractedEvidence, Passage, Quote, ground_extraction, select_passages
from .fetch import Page, fetch_page
from .llm import LLM
from .report import Diagnostics, Failure, Report, Source, audit_citations
from .search import Hit, web_search


@dataclass
class Finding:
    number: int
    title: str
    url: str
    notes: str
    quotes: list[Quote] = field(default_factory=list)
    content_sha256: str = ""
    retrieved_at: str = ""
    passages: list[Passage] = field(default_factory=list)


# Injectable seams so tests can run fully offline.
SearchFn = Callable[[str, int, Settings], list[Hit]]
FetchFn = Callable[[str], "Page | None"]


def _url_key(url: str) -> str:
    try:
        parsed = urlsplit(url.strip())
        if (
            parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username or parsed.password
        ):
            return ""
        netloc = parsed.netloc.lower()
        if (parsed.scheme, parsed.port) in {("http", 80), ("https", 443)}:
            netloc = netloc.rsplit(":", 1)[0]
        return parsed._replace(netloc=netloc, fragment="").geturl()
    except ValueError:
        return ""


def _clean_queries(values: object, tried: list[str], limit: int) -> list[str]:
    if not isinstance(values, list):
        return []
    seen = {query.casefold() for query in tried}
    result = []
    for value in values:
        if not isinstance(value, str):
            continue
        query = " ".join(value.split())
        if query and query.casefold() not in seen:
            result.append(query)
            seen.add(query.casefold())
        if len(result) == limit:
            break
    return result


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
        question = question.strip()
        if not question:
            raise ValueError("the research question must not be empty")
        findings: list[Finding] = []
        seen_urls: set[str] = set()
        diagnostics = Diagnostics(
            provider=self.settings.provider, model=self.settings.model,
            search_backend=self.settings.search_backend,
            depth_limit=self.depth, breadth_limit=self.breadth, source_limit=self.max_sources,
        )

        queries = self._plan(question, diagnostics)
        for round_index in range(self.depth):
            if not queries:
                diagnostics.stop_reason = "no_new_queries"
                break
            diagnostics.rounds += 1
            self._emit("round", f"Round {round_index + 1}: {len(queries)} queries")
            for query in queries:
                if len(findings) >= self.max_sources:
                    break
                diagnostics.queries.append(query)
                self._gather(question, query, findings, seen_urls, diagnostics)

            if len(findings) >= self.max_sources:
                diagnostics.stop_reason = "source_limit"
                break
            if round_index == self.depth - 1:
                diagnostics.stop_reason = "depth_limit"
                break
            queries = self._follow_up(question, findings, diagnostics)

        return self._synthesize(question, findings, diagnostics)

    def _plan(self, question: str, diagnostics: Diagnostics) -> list[str]:
        self._emit("plan", "Planning search queries")
        prompt = prompts.PLANNER.format(question=question, breadth=self.breadth)
        try:
            queries = self._chat_json(prompt, diagnostics)
        except Exception as exc:
            self._failure(diagnostics, "plan", question, type(exc).__name__)
            queries = []
        return _clean_queries(queries, [], self.breadth) or [question]

    def _gather(
        self, question: str, query: str, findings: list[Finding],
        seen_urls: set[str], diagnostics: Diagnostics,
    ) -> None:
        self._emit("search", query)
        try:
            hits = self.search_fn(query, self.breadth, self.settings)
        except Exception as exc:
            self._failure(diagnostics, "search", query, type(exc).__name__)
            return
        for hit in hits[:self.breadth]:
            if len(findings) >= self.max_sources:
                return
            key = _url_key(hit.url)
            if not key:
                self._failure(diagnostics, "fetch", hit.url, "InvalidURL")
                continue
            if key in seen_urls:
                diagnostics.duplicate_urls += 1
                continue
            seen_urls.add(key)
            try:
                page = self.fetch_fn(hit.url)
            except Exception as exc:
                self._failure(diagnostics, "fetch", hit.url, type(exc).__name__)
                continue
            if page is None:
                self._failure(diagnostics, "fetch", hit.url, "PageUnavailable")
                continue
            page_key = _url_key(page.url)
            if not page_key:
                self._failure(diagnostics, "fetch", hit.url, "InvalidSourceURL")
                continue
            if page_key != key and page_key in seen_urls:
                diagnostics.duplicate_urls += 1
                continue
            seen_urls.add(page_key)
            diagnostics.pages_read += 1
            retrieved_at = datetime.now(timezone.utc).isoformat()
            self._emit("read", page.title or hit.url)
            evidence = self._extract(question, query, page, diagnostics)
            if evidence is not None:
                number = len(findings) + 1
                findings.append(Finding(
                    number, page.title or hit.title, page.url, evidence.notes, evidence.quotes,
                    hashlib.sha256(page.text.encode("utf-8")).hexdigest(), retrieved_at, evidence.passages,
                ))

    def _extract(
        self, question: str, query: str, page: Page, diagnostics: Diagnostics,
    ) -> ExtractedEvidence | None:
        passages = select_passages(page.text, f"{question} {query}")
        prompt = prompts.EXTRACT.format(
            question=question,
            source=json.dumps({
                "title": page.title, "url": page.url,
                "passages": [asdict(passage) for passage in passages],
            }, ensure_ascii=False),
        )
        try:
            payload = self._chat_json(prompt, diagnostics)
        except Exception as exc:
            self._failure(diagnostics, "extract", page.url, type(exc).__name__)
            return None
        evidence = ground_extraction(payload, passages)
        if evidence is None:
            self._failure(diagnostics, "extract", page.url, "NoGroundedEvidence")
        return evidence

    def _follow_up(self, question: str, findings: list[Finding], diagnostics: Diagnostics) -> list[str]:
        self._emit("reflect", "Looking for gaps")
        prompt = prompts.FOLLOW_UP.format(
            question=question,
            breadth=self.breadth,
            notes=self._findings_blob(findings),
            tried=json.dumps(diagnostics.queries),
        )
        try:
            queries = self._chat_json(prompt, diagnostics)
        except Exception as exc:
            self._failure(diagnostics, "reflect", question, type(exc).__name__)
            return []
        return _clean_queries(queries, diagnostics.queries, self.breadth)

    def _synthesize(self, question: str, findings: list[Finding], diagnostics: Diagnostics) -> Report:
        self._emit("write", "Writing report")
        if not findings:
            body = (
                "No usable sources were found for this question. Try rephrasing it, "
                "widening the search with a larger --breadth, or checking your network connection."
            )
            return Report(question=question, body=body, status="no_sources", diagnostics=diagnostics)

        prompt = prompts.SYNTHESIZE.format(question=question, findings=self._findings_blob(findings))
        diagnostics.llm_calls += 1
        body = self.llm.chat(self._messages(prompt), max_tokens=self.settings.max_tokens)
        sources = [
            Source(f.number, f.title, f.url, f.quotes, f.content_sha256, f.retrieved_at, f.passages, f.notes)
            for f in findings
        ]
        audit = audit_citations(body, sources)
        if not audit.passed:
            self._emit("verify", "Repairing unresolved citation identifiers or paragraph coverage")
            repair = prompts.REPAIR.format(
                question=question, audit=json.dumps(asdict(audit)),
                findings=self._findings_blob(findings), draft=json.dumps(body),
            )
            diagnostics.citation_repair_attempts = 1
            diagnostics.llm_calls += 1
            try:
                candidate = self.llm.chat(self._messages(repair), max_tokens=self.settings.max_tokens)
                candidate_audit = audit_citations(candidate, sources)
                if candidate_audit.passed:
                    body, audit = candidate, candidate_audit
                else:
                    self._failure(diagnostics, "repair", question, "UnresolvedCitations")
            except Exception as exc:
                self._failure(diagnostics, "repair", question, type(exc).__name__)
        status = "complete" if audit.passed else "citation_issues"
        return Report(
            question, body, sources, status=status, citation_audit=audit, diagnostics=diagnostics,
        )

    def _findings_blob(self, findings: list[Finding]) -> str:
        return json.dumps([
            {
                "number": finding.number, "title": finding.title, "url": finding.url,
                "notes": finding.notes, "quotes": [asdict(quote) for quote in finding.quotes],
            }
            for finding in findings
        ], ensure_ascii=False)

    def _messages(self, prompt: str) -> list[dict[str, str]]:
        return [{"role": "system", "content": prompts.SYSTEM}, {"role": "user", "content": prompt}]

    def _chat_json(self, prompt: str, diagnostics: Diagnostics) -> object:
        diagnostics.llm_calls += 1
        return self.llm.chat_json(self._messages(prompt))

    def _failure(self, diagnostics: Diagnostics, stage: str, target: str, error_type: str) -> None:
        diagnostics.failures.append(Failure(stage, target, error_type))
        self._emit("warning", f"{stage}: {error_type}")

    def _emit(self, kind: str, message: str) -> None:
        self.on_event(kind, message)
