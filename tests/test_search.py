from sleuth.search import _clean, _parse_ddg, _unwrap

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
