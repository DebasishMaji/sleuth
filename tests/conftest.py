"""Shared fakes so the whole suite runs offline."""
from __future__ import annotations

import json

import pytest

from sleuth.config import Settings
from sleuth.fetch import Page
from sleuth.search import Hit


@pytest.fixture
def settings() -> Settings:
    return Settings(
        base_url="http://localhost:0/v1",
        api_key="test",
        model="test-model",
        provider="test",
        search_backend="duckduckgo",
    )


class FakeLLM:
    """Scripted LLM. Returns queued replies in order, falling back to a default."""

    def __init__(self, replies=None, default="synthesized report [1]"):
        self.replies = list(replies or [])
        self.default = default
        self.calls: list[list[dict]] = []

    def _next(self):
        return self.replies.pop(0) if self.replies else self.default

    def chat(self, messages, **kwargs):
        self.calls.append(messages)
        return self._next()

    def chat_json(self, messages, **kwargs):
        from sleuth.llm import extract_json

        self.calls.append(messages)
        return extract_json(self._next())


def make_hit(url="https://example.com/a", title="A page", snippet="snippet"):
    return Hit(title=title, url=url, snippet=snippet)


def make_page(url="https://example.com/a", title="A page", text="Useful facts about the topic."):
    return Page(url=url, title=title, text=text)


def extraction(notes="The source describes the topic.", quote="Relevant content about the topic."):
    return json.dumps({"notes": notes, "quotes": [quote] if quote else []})
