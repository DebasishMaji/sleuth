"""Reproducible offline contracts, not a model-quality or factuality benchmark.

Run from the checkout with: python -m examples.evaluate_research
"""
from __future__ import annotations

import argparse
import hashlib
import json

from sleuth.agent import ResearchAgent
from sleuth.config import Settings
from sleuth.fetch import Page
from sleuth.llm import extract_json
from sleuth.search import Hit

FACT = "The synthetic launch year is 2042."
URL = "https://fixtures.invalid/record"


class ScriptedModel:
    def __init__(self, replies: list[str]):
        self.replies = list(replies)

    def chat(self, messages, **kwargs):
        if not self.replies:
            raise AssertionError("unexpected extra model call")
        return self.replies.pop(0)

    def chat_json(self, messages, **kwargs):
        return extract_json(self.chat(messages, **kwargs))


def _extraction(quote: str, notes: str = FACT) -> str:
    return json.dumps({"notes": notes, "quotes": [quote]})


def _snapshots_match(report, pages: dict[str, str]) -> bool:
    for source in report.sources:
        original = pages[source.url]
        if source.content_sha256 != hashlib.sha256(original.encode()).hexdigest():
            return False
        if not source.quotes or not source.passages:
            return False
        for passage in source.passages:
            if original[passage.start:passage.end] != passage.text:
                return False
        for quote in source.quotes:
            if original[quote.start:quote.end] != quote.text:
                return False
            if not any(
                passage.start <= quote.start < quote.end <= passage.end
                and passage.text[quote.start - passage.start:quote.end - passage.start] == quote.text
                for passage in source.passages
            ):
                return False
    return True


def run_evaluation(*, opening_only: bool = False) -> dict:
    settings = Settings(
        "http://offline.invalid", "", "scripted-offline", "offline", "fixture",
    )
    cases = [
        {
            "name": "grounded_answer", "text": FACT,
            "replies": ['["launch year"]', _extraction(FACT), "The launch year is 2042 [1]."],
            "status": "complete", "sources": 1,
        },
        {
            "name": "late_evidence", "text": "Background. " * 1200 + FACT,
            "replies": ['["launch year"]', _extraction(FACT), "The launch year is 2042 [1]."],
            "status": "complete", "sources": 1,
        },
        {
            "name": "fabricated_excerpt", "text": FACT,
            "replies": ['["launch year"]', _extraction("The synthetic launch year is 2043.")],
            "status": "no_sources", "sources": 0,
        },
        {
            "name": "unknown_citation_repair", "text": FACT,
            "replies": [
                '["launch year"]', _extraction(FACT), "Launch is 2042 [404].", "Launch is 2042 [1].",
            ],
            "status": "complete", "sources": 1,
        },
        {
            "name": "unresolved_citation", "text": FACT,
            "replies": [
                '["launch year"]', _extraction(FACT), "Launch is 2042 [404].", "Still [404].",
            ],
            "status": "citation_issues", "sources": 1,
        },
        {
            "name": "partial_search_failure", "text": FACT,
            "replies": ['["unavailable", "launch year"]', _extraction(FACT), "Launch is 2042 [1]."],
            "status": "complete", "sources": 1,
        },
        {
            "name": "multi_hop_follow_up", "text": FACT,
            "replies": [
                '["site"]', _extraction("The synthetic laboratory is in Westport."),
                '["site", "launch year"]', _extraction(FACT),
                "The laboratory is in Westport [1]. Launch is 2042 [2].",
            ],
            "status": "complete", "sources": 2,
        },
        {
            "name": "semantic_negative_control", "text": FACT,
            "replies": [
                '["launch year"]', _extraction(FACT, "The launch year is 2043."),
                "The launch year is 2043 [1].",
            ],
            "status": "complete", "sources": 1,
        },
    ]
    results = []
    for case in cases:
        pages = {URL: case["text"]}
        if case["name"] == "multi_hop_follow_up":
            pages[URL + "/site"] = "The synthetic laboratory is in Westport."

        def search(query, k, config, *, case=case):
            if case["name"] == "partial_search_failure" and query == "unavailable":
                raise TimeoutError("synthetic outage")
            url = URL + "/site" if query == "site" else URL
            return [Hit("Synthetic record", url, "")]

        model = ScriptedModel(case["replies"])
        report = ResearchAgent(
            model, settings, depth=2 if case["sources"] == 2 else 1, breadth=2,
            max_sources=case["sources"] or 1,
            search_fn=search,
            fetch_fn=lambda url, pages=pages: Page(
                url, "Synthetic record", pages[url][:6000] if opening_only else pages[url],
            ),
        ).run("What is the synthetic laboratory's launch year and location?")
        matching = _snapshots_match(report, pages)
        contract = report.status == case["status"] and len(report.sources) == case["sources"]
        contract = contract and matching and not model.replies
        if case["name"] == "late_evidence":
            contract = contract and report.sources[0].quotes[0].start > 6000
        if case["name"] == "partial_search_failure":
            contract = contract and any(failure.stage == "search" for failure in report.diagnostics.failures)
        if case["name"] == "multi_hop_follow_up":
            contract = contract and report.diagnostics.queries == ["site", "launch year"]
        if case["name"] == "unknown_citation_repair":
            contract = contract and "[404]" not in report.body and "[1]" in report.body
        if case["name"] == "unresolved_citation":
            contract = contract and report.citation_audit.unknown_citations == ["404"]
        if case["name"] == "semantic_negative_control":
            contract = contract and "2043" in report.body and "2043" not in pages[URL]
        results.append({
            "case": case["name"], "contract_passed": bool(contract), "status": report.status,
            "sources": len(report.sources),
            "quote_spans_match_snapshots": matching if report.sources else None,
            "citation_identifier_checks_passed": (
                report.citation_audit.passed if report.citation_audit is not None else None
            ),
            "known_false_answer_negative_control": case["name"] == "semantic_negative_control",
            "logical_model_calls": report.diagnostics.llm_calls,
        })
    return {
        "evaluation": "offline-evidence-contracts/1",
        "retrieval_view": "opening-6000-character ablation" if opening_only else "full fixture text",
        "external_services": "none: scripted model and injected search/fetch",
        "passed": sum(result["contract_passed"] for result in results),
        "total": len(results),
        "cases": results,
        "limitations": [
            "Passing contracts is not factual accuracy, semantic entailment, or a live model benchmark.",
            "The semantic negative control is intentionally false despite valid quotes and citation IDs.",
            "No ALCE, FRAMES, ReAct, or Self-RAG benchmark/training results are reproduced.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--opening-only", action="store_true",
        help="ablate retrieval to the opening 6000 characters; the late-evidence contract should fail",
    )
    args = parser.parse_args()
    result = run_evaluation(opening_only=args.opening_only)
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] == result["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
