"""The research report data structure and its Markdown rendering."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from .evidence import Passage, Quote


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


@dataclass
class Source:
    number: int
    title: str
    url: str
    quotes: list[Quote] = field(default_factory=list)
    content_sha256: str = ""
    retrieved_at: str = ""
    passages: list[Passage] = field(default_factory=list)
    notes: str = ""


@dataclass
class Failure:
    stage: str
    target: str
    error_type: str


@dataclass
class Diagnostics:
    provider: str = ""
    model: str = ""
    search_backend: str = ""
    depth_limit: int = 0
    breadth_limit: int = 0
    source_limit: int = 0
    rounds: int = 0
    queries: list[str] = field(default_factory=list)
    llm_calls: int = 0
    pages_read: int = 0
    duplicate_urls: int = 0
    citation_repair_attempts: int = 0
    stop_reason: str = ""
    failures: list[Failure] = field(default_factory=list)


@dataclass
class CitationAudit:
    cited_sources: list[int] = field(default_factory=list)
    unknown_citations: list[str] = field(default_factory=list)
    unsupported_citations: list[str] = field(default_factory=list)
    uncited_paragraphs: list[int] = field(default_factory=list)
    prose_paragraphs: int = 0

    @property
    def passed(self) -> bool:
        return bool(
            self.cited_sources and not self.unknown_citations
            and not self.unsupported_citations and not self.uncited_paragraphs
        )


_CITATION = re.compile(r"(?<![!\\])\[([0-9][0-9,\s-]*)\]")


def audit_citations(body: str, sources: list[Source]) -> CitationAudit:
    """Check reference IDs and paragraph coverage, not whether claims follow from sources."""
    audit = CitationAudit()
    known = {str(source.number): source.number for source in sources}
    lines = []
    fence = ""
    for line in body.splitlines():
        stripped = line.lstrip()
        marker = re.match(r"(`{3,}|~{3,})", stripped)
        if marker:
            token = marker.group()
            if not fence:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = ""
            continue
        if fence or re.match(r"^#{1,6}\s", stripped) or re.fullmatch(r"[-=*_ ]{3,}", stripped):
            continue
        if re.match(r"(?:[-*+]|\d+[.)])\s", stripped):
            lines.append("")
        lines.append(line)
    prose = re.sub(r"(`+).*?\1", "", "\n".join(lines), flags=re.S)
    paragraphs = [paragraph for paragraph in re.split(r"\n\s*\n", prose) if paragraph.strip()]
    audit.prose_paragraphs = len(paragraphs)
    for index, paragraph in enumerate(paragraphs, 1):
        has_known = False
        for match in _CITATION.finditer(paragraph):
            suffix = re.match(r"[ \t]*(\(|:|\[(?![0-9][0-9,\s-]*\]))", paragraph[match.end():])
            if "-" in match.group(1) or suffix:
                token = match.group() + (suffix.group(1) if suffix else "")
                if token not in audit.unsupported_citations:
                    audit.unsupported_citations.append(token)
                continue
            for value in match.group(1).split(","):
                value = value.strip()
                if value in known:
                    has_known = True
                    if known[value] not in audit.cited_sources:
                        audit.cited_sources.append(known[value])
                elif value not in audit.unknown_citations:
                    audit.unknown_citations.append(value)
        if not has_known:
            audit.uncited_paragraphs.append(index)
    return audit


@dataclass
class Report:
    question: str
    body: str
    sources: list[Source] = field(default_factory=list)
    generated_at: str = field(default_factory=_now)
    status: str = "complete"
    citation_audit: CitationAudit | None = None
    diagnostics: Diagnostics = field(default_factory=Diagnostics)

    def to_dict(self) -> dict:
        audit = asdict(self.citation_audit) if self.citation_audit is not None else None
        if audit is not None:
            audit["passed"] = self.citation_audit.passed
        return {
            "question": self.question,
            "report": self.body,
            "sources": [asdict(source) for source in self.sources],
            "generated_at": self.generated_at,
            "status": self.status,
            "citation_audit": audit,
            "diagnostics": asdict(self.diagnostics),
        }

    def to_markdown(self) -> str:
        lines = [f"# {self.question}", "", self.body.strip(), ""]
        if self.citation_audit is not None:
            audit = self.citation_audit
            result = "passed" if audit.passed else "UNRESOLVED"
            lines.extend([
                "## Evidence audit", "",
                f"Citation identifier/paragraph checks: **{result}**. "
                f"Unknown references: {', '.join(audit.unknown_citations) or 'none'}. "
                f"Uncited prose paragraphs: {len(audit.uncited_paragraphs)}.",
                f"Unsupported citation syntax: {', '.join(audit.unsupported_citations) or 'none'}.",
                "Quotation matching and citation checks do not establish factual truth, "
                "source credibility, or semantic support for a claim.", "",
            ])
        if self.diagnostics.failures:
            lines.extend([
                f"Research encountered {len(self.diagnostics.failures)} failed or rejected steps; "
                "the JSON diagnostics record their stages and error types.", "",
            ])
        if self.sources:
            lines.append("## Sources")
            lines.append("")
            for source in self.sources:
                title = source.title or source.url
                lines.append(f"{source.number}. [{title}]({source.url})")
                if source.retrieved_at:
                    lines.append(
                        f"   Retrieved: {source.retrieved_at}. Page-text SHA-256: `{source.content_sha256}`."
                    )
                for quote in source.quotes:
                    lines.append("")
                    lines.extend(f"   > {line}" for line in quote.text.splitlines())
                    lines.append(f"   Page-text character offsets: `{quote.start}:{quote.end}`.")
            lines.append("")
        lines.append("---")
        lines.append(
            f"Report generated by Sleuth on {self.generated_at}. "
            "Sleuth is an open-source research agent by Debasish Maji "
            "(https://thrivewithai.live)."
        )
        return "\n".join(lines)
