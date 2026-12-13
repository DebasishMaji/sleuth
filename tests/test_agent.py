import hashlib
import json

import pytest
from conftest import FakeLLM, extraction, make_hit, make_page

from sleuth.agent import ResearchAgent


def _fetch_ok(url):
    return make_page(url=url, title=f"Title for {url}", text="Relevant content about the topic.")


def test_full_loop_produces_cited_report(settings):
    llm = FakeLLM(
        replies=[
            json.dumps(["query one", "query two"]),  # plan
            extraction("Note from source one."),      # extract page 1
            extraction("Note from source two."),      # extract page 2
            "The answer combines both [1][2].",       # synthesize
        ]
    )
    events = []
    agent = ResearchAgent(
        llm,
        settings,
        depth=1,
        breadth=2,
        max_sources=2,
        on_event=lambda k, m: events.append(k),
        search_fn=lambda q, k, s: [make_hit(url="https://a.test/1"), make_hit(url="https://b.test/2")],
        fetch_fn=_fetch_ok,
    )
    report = agent.run("How does X work?")

    assert len(report.sources) == 2
    assert "[1][2]" in report.body
    assert "plan" in events and "write" in events
    assert report.status == "complete"
    assert report.citation_audit.passed
    assert report.diagnostics.llm_calls == 4
    for source in report.sources:
        page = _fetch_ok(source.url)
        assert source.content_sha256 == hashlib.sha256(page.text.encode()).hexdigest()
        assert source.retrieved_at
        assert all(page.text[quote.start:quote.end] == quote.text for quote in source.quotes)
    assert all(messages[0]["role"] == "system" for messages in llm.calls)


def test_irrelevant_notes_are_skipped(settings):
    llm = FakeLLM(
        replies=[
            json.dumps(["q1"]),
            extraction("", ""),           # first page irrelevant
            extraction("Useful note."),    # second page relevant
            "final [1]",
        ]
    )
    agent = ResearchAgent(
        llm,
        settings,
        depth=1,
        breadth=2,
        max_sources=5,
        search_fn=lambda q, k, s: [make_hit(url="https://a.test/1"), make_hit(url="https://b.test/2")],
        fetch_fn=_fetch_ok,
    )
    report = agent.run("q")
    assert len(report.sources) == 1
    assert report.sources[0].url == "https://b.test/2"


def test_no_findings_returns_graceful_message(settings):
    llm = FakeLLM(replies=[json.dumps(["q1"])])
    agent = ResearchAgent(
        llm,
        settings,
        depth=1,
        breadth=1,
        search_fn=lambda q, k, s: [],
        fetch_fn=_fetch_ok,
    )
    report = agent.run("q")
    assert report.sources == []
    assert "No usable sources" in report.body


def test_duplicate_urls_visited_once(settings):
    llm = FakeLLM(replies=[json.dumps(["q1"]), extraction("note a"), "final [1]"])
    calls = []

    def fetch(url):
        calls.append(url)
        return _fetch_ok(url)

    agent = ResearchAgent(
        llm,
        settings,
        depth=1,
        breadth=3,
        search_fn=lambda q, k, s: [make_hit(url="https://same.test/x"), make_hit(url="https://same.test/x")],
        fetch_fn=fetch,
    )
    agent.run("q")
    assert calls == ["https://same.test/x"]


@pytest.mark.parametrize("repair,expected_status", [
    ("A corrected answer [1].", "complete"),
    ("Still invented [999].", "citation_issues"),
    ("", "citation_issues"),
])
def test_citation_repair_is_bounded_and_keeps_valid_drafts(settings, repair, expected_status):
    original = "An invented reference [999]."
    llm = FakeLLM([json.dumps(["q"]), extraction(), original, repair])
    agent = ResearchAgent(
        llm, settings, depth=1, breadth=1,
        search_fn=lambda q, k, s: [make_hit()], fetch_fn=_fetch_ok,
    )
    report = agent.run("q")
    assert report.status == expected_status
    assert report.diagnostics.citation_repair_attempts == 1
    assert len(llm.calls) == 4
    assert report.body == (repair if expected_status == "complete" else original)
    assert report.citation_audit.unknown_citations == ([] if expected_status == "complete" else ["999"])


def test_failed_repair_keeps_original_audited_draft(settings):
    class BrokenRepair(FakeLLM):
        def chat(self, messages, **kwargs):
            if "Repair only" in messages[-1]["content"]:
                raise TimeoutError("provider-specific private response")
            return super().chat(messages, **kwargs)

    llm = BrokenRepair([json.dumps(["q"]), extraction(), "Uncited draft."])
    agent = ResearchAgent(
        llm, settings, depth=1, breadth=1,
        search_fn=lambda q, k, s: [make_hit()], fetch_fn=_fetch_ok,
    )
    report = agent.run("q")
    assert report.body == "Uncited draft."
    assert report.status == "citation_issues"
    assert report.diagnostics.llm_calls == 4
    assert report.diagnostics.failures[-1].stage == "repair"
    assert "private response" not in json.dumps(report.to_dict())


def test_search_and_fetch_failures_do_not_abort_remaining_queries(settings):
    def search(query, k, config):
        if query == "down":
            raise RuntimeError("sensitive provider response")
        return [
            make_hit(url="https://broken.test/"),
            make_hit(url="file:///not-a-web-source"),
            make_hit(url="https://working.test/"),
        ]

    def fetch(url):
        if "broken" in url:
            raise TimeoutError
        return _fetch_ok(url)

    llm = FakeLLM([json.dumps(["down", "up"]), extraction(), "Recovered answer [1]."])
    report = ResearchAgent(
        llm, settings, depth=1, breadth=3, search_fn=search, fetch_fn=fetch,
    ).run("q")
    assert report.status == "complete"
    assert report.sources[0].url == "https://working.test/"
    assert report.diagnostics.queries == ["down", "up"]
    assert [failure.error_type for failure in report.diagnostics.failures] == [
        "RuntimeError", "TimeoutError", "InvalidURL",
    ]
    assert "sensitive provider response" not in json.dumps(report.to_dict())


def test_follow_up_deduplicates_whitespace_case_and_invalid_queries(settings):
    llm = FakeLLM([
        json.dumps(["first query", " FIRST  query ", {"bad": "query"}]),
        extraction(),
        json.dumps([" First Query ", 42, "second query", "SECOND QUERY"]),
        extraction(),
        "The sources agree [1][2].",
    ])
    report = ResearchAgent(
        llm, settings, depth=3, breadth=3, max_sources=2,
        search_fn=lambda q, k, s: [make_hit(url=f"https://example.test/{q.replace(' ', '-')}")],
        fetch_fn=_fetch_ok,
    ).run("q")
    assert report.diagnostics.queries == ["first query", "second query"]
    assert report.diagnostics.rounds == 2
    assert report.diagnostics.stop_reason == "source_limit"
    assert report.diagnostics.llm_calls == 5


def test_fragment_equivalent_urls_and_redirect_targets_are_not_read_twice(settings):
    calls = []

    def fetch(url):
        calls.append(url)
        return _fetch_ok("https://final.test/article")

    report = ResearchAgent(
        FakeLLM([json.dumps(["q"]), extraction(), "Answer [1]."]),
        settings, depth=1, breadth=3,
        search_fn=lambda q, k, s: [
            make_hit(url="https://ORIGIN.test:443/a#one"),
            make_hit(url="https://origin.test/a#two"),
            make_hit(url="https://final.test/article"),
        ], fetch_fn=fetch,
    ).run("q")
    assert calls == ["https://ORIGIN.test:443/a#one"]
    assert report.sources[0].url == "https://final.test/article"
    assert report.diagnostics.duplicate_urls == 2


def test_invented_quotes_are_rejected_without_using_a_synthesis_call(settings):
    llm = FakeLLM([json.dumps(["q"]), extraction(quote="Text that does not exist.")])
    report = ResearchAgent(
        llm, settings, depth=1, breadth=1,
        search_fn=lambda q, k, s: [make_hit()], fetch_fn=_fetch_ok,
    ).run("q")
    assert report.status == "no_sources"
    assert not report.sources
    assert len(llm.calls) == 2
    assert report.diagnostics.failures[0].error_type == "NoGroundedEvidence"


def test_each_run_has_fresh_diagnostics_and_honors_the_hit_budget(settings):
    llm = FakeLLM([json.dumps(["q"]), extraction(), "Answer [1]."] * 2)
    calls = []

    def fetch(url):
        calls.append(url)
        return _fetch_ok(url)

    agent = ResearchAgent(
        llm, settings, depth=1, breadth=1,
        search_fn=lambda q, k, s: [make_hit(), make_hit(url="https://extra.test/")], fetch_fn=fetch,
    )
    first, second = agent.run("q"), agent.run("q")
    assert len(calls) == 2
    assert first.diagnostics is not second.diagnostics
    assert first.diagnostics.llm_calls == second.diagnostics.llm_calls == 3
    assert first.diagnostics.queries == second.diagnostics.queries == ["q"]
