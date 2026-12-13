import pytest

from sleuth.report import Report, Source, audit_citations


def test_markdown_includes_question_body_and_sources():
    report = Report(
        question="What is X?",
        body="X is a thing [1].",
        sources=[Source(1, "Ref One", "https://example.com/one")],
    )
    md = report.to_markdown()
    assert "# What is X?" in md
    assert "X is a thing [1]." in md
    assert "## Sources" in md
    assert "1. [Ref One](https://example.com/one)" in md
    assert "thrivewithai.live" in md


def test_source_falls_back_to_url_when_untitled():
    report = Report(question="Q", body="body", sources=[Source(1, "", "https://example.com/x")])
    md = report.to_markdown()
    assert "1. [https://example.com/x](https://example.com/x)" in md


def test_no_sources_still_valid():
    report = Report(question="Q", body="no findings", sources=[])
    md = report.to_markdown()
    assert "## Sources" not in md
    assert "no findings" in md


@pytest.mark.parametrize("body,unknown,uncited", [
    ("First [1].\n\nSecond [2].", [], []),
    ("First [1, 2].", [], []),
    ("Adjacent citations [1][2].", [], []),
    ("First [1].\n\nAn unsupported paragraph.", [], [2]),
    ("First [1].\n\nUnknown [999].", ["999"], [2]),
    ("Only a Markdown link [1](https://other.test).", [], [1]),
    ("Only code `[1]`.", [], [1]),
    ("# Heading\n\n```\nArray[999]\n```\n\nSupported [1].", [], []),
    ("- Supported [1].\n- Missing citation.", [], [2]),
])
def test_citation_audit_distinguishes_prose_identifiers_links_and_code(body, unknown, uncited):
    audit = audit_citations(body, [Source(1, "A", "https://a.test"), Source(2, "B", "https://b.test")])
    assert audit.unknown_citations == unknown
    assert audit.uncited_paragraphs == uncited
    assert audit.unsupported_citations == (["[1]("] if "Markdown link" in body else [])
    assert audit.passed == (not unknown and not uncited)


@pytest.mark.parametrize("body", ["", "# Heading only", "```\n[1]\n```"])
def test_empty_or_code_only_responses_never_pass_audit(body):
    assert not audit_citations(body, [Source(1, "A", "https://a.test")]).passed


def test_json_and_markdown_expose_unresolved_checks_without_claiming_truth():
    report = Report(
        "Q", "Uncited answer.", [Source(1, "A", "https://a.test")],
        status="citation_issues",
        citation_audit=audit_citations("Uncited answer.", [Source(1, "A", "https://a.test")]),
    )
    assert report.to_dict()["citation_audit"]["passed"] is False
    assert report.to_dict()["citation_audit"]["uncited_paragraphs"] == [1]
    assert "**UNRESOLVED**" in report.to_markdown()
    assert "do not establish factual truth" in report.to_markdown()


@pytest.mark.parametrize("body,unsupported", [
    ("A known citation [1] cannot hide a numeric link [999](https://other.test).", "[999]("),
    ("Citation ranges [1-2] are not supported.", "[1-2]"),
    ("Footnote syntax [1][label] is not a citation.", "[1]["),
])
def test_unsupported_citations_cannot_hide_beside_valid_identifiers(body, unsupported):
    audit = audit_citations(body, [Source(1, "A", "https://a.test")])
    assert not audit.passed
    assert audit.unsupported_citations == [unsupported]
