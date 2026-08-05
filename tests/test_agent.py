import json

from conftest import FakeLLM, make_hit, make_page

from sleuth.agent import ResearchAgent


def _fetch_ok(url):
    return make_page(url=url, title=f"Title for {url}", text="Relevant content about the topic.")


def test_full_loop_produces_cited_report(settings):
    llm = FakeLLM(
        replies=[
            json.dumps(["query one", "query two"]),  # plan
            "Note from source one.",                  # extract page 1
            "Note from source two.",                  # extract page 2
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


def test_irrelevant_notes_are_skipped(settings):
    llm = FakeLLM(
        replies=[
            json.dumps(["q1"]),
            "NONE",                       # first page irrelevant
            "Useful note.",               # second page relevant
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
    llm = FakeLLM(replies=[json.dumps(["q1"]), "note a", "final [1]"])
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
