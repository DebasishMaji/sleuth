import pytest

from sleuth.evidence import PASSAGE_CHARS, ground_extraction, select_passages


def test_late_relevant_passage_is_selected_with_original_offsets():
    text = "Background. " * 1200 + "The heliostat throughput increased by 17 percent." + " Appendix." * 500
    passages = select_passages(text, "How much did heliostat throughput increase?")
    assert len(passages) <= 3
    assert sum(len(passage.text) for passage in passages) <= 3 * PASSAGE_CHARS
    assert any("heliostat throughput" in passage.text for passage in passages)
    assert all(text[passage.start:passage.end] == passage.text for passage in passages)
    assert passages == select_passages(text, "How much did heliostat throughput increase?")


def test_quotes_keep_actual_whitespace_and_cannot_join_separate_passages():
    text = "The engine\n  ships in May. " + "irrelevant " * 1000 + "The price is 42."
    passages = select_passages(text, "engine ships")
    evidence = ground_extraction(
        {"notes": "The source describes delivery.", "quotes": ["The engine ships in May.", "invented quote"]},
        passages,
    )
    assert evidence is not None
    assert len(evidence.quotes) == 1
    quote = evidence.quotes[0]
    assert quote.text == text[quote.start:quote.end] == "The engine\n  ships in May."
    assert ground_extraction({"notes": "Combined.", "quotes": ["May. The price"]}, passages) is None


@pytest.mark.parametrize("payload", [
    "unstructured notes",
    {"notes": "A claim with no evidence.", "quotes": ["not present in the page"]},
    {"notes": 42, "quotes": ["The real source."]},
    {"notes": "A claim.", "quotes": "The real source."},
    {"notes": "", "quotes": ["The real source."]},
])
def test_ungrounded_or_malformed_extractions_fail_closed(payload):
    assert ground_extraction(payload, select_passages("The real source.", "source")) is None


def test_matching_text_outside_selected_passages_is_not_credited():
    text = "context " * 5000 + "A unique out-of-context claim."
    passages = select_passages(text, "context")
    assert ground_extraction({"notes": "Claim.", "quotes": ["out-of-context claim"]}, passages) is None
