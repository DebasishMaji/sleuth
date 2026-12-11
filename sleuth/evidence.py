"""Bounded passage selection and quotations anchored to fetched page text."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

PASSAGE_CHARS = 3000
PASSAGE_OVERLAP = 300
MAX_PASSAGES = 3
MAX_QUOTES = 4
MAX_QUOTE_CHARS = 800
MAX_NOTES_CHARS = 2000
_STOP_WORDS = frozenset(
    "a an and are as at be by can do does for from how in is it of on or that the "
    "their this to was were what when where which who why with".split()
)


@dataclass(frozen=True)
class Passage:
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class Quote:
    text: str
    start: int
    end: int


@dataclass
class ExtractedEvidence:
    notes: str
    quotes: list[Quote]
    passages: list[Passage]


def select_passages(text: str, question: str) -> list[Passage]:
    """Rank overlapping windows by distinct query-term overlap, then restore page order."""
    if not text:
        return []
    terms = set(re.findall(r"\w+", question.casefold())) - _STOP_WORDS
    candidates = []
    for start in range(0, len(text), PASSAGE_CHARS - PASSAGE_OVERLAP):
        end = min(start + PASSAGE_CHARS, len(text))
        passage = Passage(start, end, text[start:end])
        words = set(re.findall(r"\w+", passage.text.casefold()))
        candidates.append((len(terms & words), passage))
        if end == len(text):
            break
    ranked = sorted(candidates, key=lambda item: (-item[0], item[1].start))
    return sorted((passage for _, passage in ranked[:MAX_PASSAGES]), key=lambda passage: passage.start)


def ground_extraction(payload: Any, passages: list[Passage]) -> ExtractedEvidence | None:
    """Retain only quotes present in model-visible passages, tolerating whitespace differences."""
    if not isinstance(payload, dict):
        return None
    notes, quotes = payload.get("notes"), payload.get("quotes")
    if not isinstance(notes, str) or not notes.strip() or not isinstance(quotes, list):
        return None
    grounded: list[Quote] = []
    seen: set[tuple[int, int]] = set()
    for quote in quotes[:MAX_QUOTES]:
        if not isinstance(quote, str) or not quote.strip() or len(quote) > MAX_QUOTE_CHARS:
            continue
        pattern = re.compile(r"\s+".join(re.escape(word) for word in quote.split()))
        for passage in passages:
            match = pattern.search(passage.text)
            if match is None:
                continue
            start, end = passage.start + match.start(), passage.start + match.end()
            if (start, end) not in seen:
                grounded.append(Quote(match.group(), start, end))
                seen.add((start, end))
            break
    if not grounded:
        return None
    return ExtractedEvidence(notes.strip()[:MAX_NOTES_CHARS], grounded, passages)
