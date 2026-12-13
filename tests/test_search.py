import io
import json
from urllib.error import HTTPError

import pytest
from conftest import FakeLLM, extraction, make_page

from sleuth.agent import ResearchAgent
from sleuth.search import _clean, _parse_ddg, _unwrap, web_search

_SAMPLE = """
<div class="result">
  <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fgil&amp;rut=x">
    The Python <b>GIL</b> explained
  </a>
  <a class="result__snippet" href="https://example.com/gil">
    A short <b>summary</b> of the global interpreter lock.
  </a>
</div>
<div class="result">
  <a class="result__a" href="https://other.org/threads">Threads &amp; concurrency</a>
  <a class="result__snippet" href="https://other.org/threads">How threading works.</a>
</div>
"""


def test_parse_returns_hits():
    hits = _parse_ddg(_SAMPLE)
    assert len(hits) == 2
    assert hits[0].title == "The Python GIL explained"
    assert hits[0].url == "https://example.com/gil"
    assert "global interpreter lock" in hits[0].snippet
    assert hits[1].title == "Threads & concurrency"
    assert hits[1].url == "https://other.org/threads"


def test_unwrap_redirect():
    wrapped = "//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fpage&rut=abc"
    assert _unwrap(wrapped) == "https://example.com/page"


def test_unwrap_protocol_relative():
    assert _unwrap("//example.com/x") == "https://example.com/x"


def test_clean_strips_tags_and_entities():
    assert _clean("a <b>bold</b> &amp; clear") == "a bold & clear"


def test_parse_empty():
    assert _parse_ddg("<html></html>") == []


@pytest.mark.parametrize("backend", ["duckduckgo", "tavily", "serper"])
@pytest.mark.parametrize("failure", ["timeout", "http"])
def test_backend_outages_propagate_instead_of_looking_like_empty_results(
    settings, monkeypatch, backend, failure,
):
    settings.search_backend = backend
    monkeypatch.setenv("TAVILY_API_KEY", "test-only")
    monkeypatch.setenv("SERPER_API_KEY", "test-only")
    error = (
        TimeoutError("private error detail") if failure == "timeout"
        else HTTPError("https://provider.invalid", 503, "unavailable", {}, io.BytesIO(b"private body"))
    )

    def unavailable(*args, **kwargs):
        raise error

    monkeypatch.setattr("sleuth.search._get", unavailable)
    with pytest.raises(type(error)) as caught:
        web_search("query", 2, settings)
    assert caught.value is error


@pytest.mark.parametrize("backend,response", [
    ("duckduckgo", "<html>No results.</html>"),
    ("tavily", '{"results": []}'),
    ("serper", '{"organic": []}'),
])
def test_valid_empty_results_remain_successful(settings, monkeypatch, backend, response):
    settings.search_backend = backend
    monkeypatch.setenv("TAVILY_API_KEY", "test-only")
    monkeypatch.setenv("SERPER_API_KEY", "test-only")
    monkeypatch.setattr("sleuth.search._get", lambda *args, **kwargs: response)
    assert web_search("query", 2, settings) == []


@pytest.mark.parametrize("backend", ["duckduckgo", "tavily", "serper"])
def test_real_backends_record_failure_and_continue_other_queries(settings, monkeypatch, backend):
    settings.search_backend = backend
    monkeypatch.setenv("TAVILY_API_KEY", "test-only")
    monkeypatch.setenv("SERPER_API_KEY", "test-only")
    url = "https://source.test/evidence"
    responses = {
        "duckduckgo": f'<a class="result__a" href="{url}">Evidence</a>',
        "tavily": json.dumps({"results": [{"title": "Evidence", "url": url, "content": "Evidence"}]}),
        "serper": json.dumps({"organic": [{"title": "Evidence", "link": url, "snippet": "Evidence"}]}),
    }
    calls = []

    def get(*args, **kwargs):
        calls.append(args)
        if len(calls) == 1:
            raise HTTPError(
                "https://provider.invalid/private", 503, "private error detail", {},
                io.BytesIO(b"private provider body"),
            )
        return responses[backend]

    monkeypatch.setattr("sleuth.search._get", get)
    model = FakeLLM([
        '["unavailable query", "working query"]',
        extraction(quote="The source reports successful recovery."),
        "The source reports recovery [1].",
    ])
    report = ResearchAgent(
        model, settings, depth=1, breadth=2,
        fetch_fn=lambda target: make_page(url=target, text="The source reports successful recovery."),
    ).run("What evidence is available?")
    assert report.status == "complete"
    assert report.sources[0].url == url
    assert report.diagnostics.queries == ["unavailable query", "working query"]
    assert len(report.diagnostics.failures) == 1
    failure = report.diagnostics.failures[0]
    assert (failure.stage, failure.target, failure.error_type) == (
        "search", "unavailable query", "HTTPError",
    )
    assert "private" not in json.dumps(report.to_dict())
    assert len(calls) == 2
