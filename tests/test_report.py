from sleuth.report import Report, Source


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
