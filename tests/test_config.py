import os

from sleuth.config import PROVIDERS, load_settings


def _clear(monkeypatch):
    for key in list(os.environ):
        if key.startswith(("SLEUTH_", "OPENAI_", "TAVILY_", "SERPER_")):
            monkeypatch.delenv(key, raising=False)


def test_provider_preset_applied(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("SLEUTH_API_KEY", "gsk_x")
    settings = load_settings(provider="groq")
    assert settings.base_url == PROVIDERS["groq"][0]
    assert settings.model == PROVIDERS["groq"][1]
    assert settings.provider == "groq"


def test_explicit_model_overrides_preset(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("SLEUTH_API_KEY", "sk_x")
    settings = load_settings(provider="openai", model="gpt-4o")
    assert settings.model == "gpt-4o"


def test_ollama_needs_no_key(monkeypatch):
    _clear(monkeypatch)
    settings = load_settings(provider="ollama")
    assert settings.api_key == "local"
    assert "11434" in settings.base_url


def test_search_backend_prefers_tavily(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("SLEUTH_API_KEY", "x")
    monkeypatch.setenv("TAVILY_API_KEY", "tvly_x")
    assert load_settings(provider="openai").search_backend == "tavily"


def test_search_backend_defaults_to_ddg(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("SLEUTH_API_KEY", "x")
    assert load_settings(provider="openai").search_backend == "duckduckgo"


def test_base_url_infers_provider(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("SLEUTH_API_KEY", "x")
    settings = load_settings(base_url="https://api.groq.com/openai/v1")
    assert settings.provider == "groq"
