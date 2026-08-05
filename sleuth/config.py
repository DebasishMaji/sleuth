"""Configuration: provider presets, environment loading, and settings."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# base_url, default model. Any OpenAI-compatible endpoint works.
PROVIDERS: dict[str, tuple[str, str]] = {
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini"),
    "groq": ("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    "openrouter": ("https://openrouter.ai/api/v1", "meta-llama/llama-3.3-70b-instruct"),
    "together": ("https://api.together.xyz/v1", "meta-llama/Llama-3.3-70B-Instruct-Turbo"),
    "ollama": ("http://localhost:11434/v1", "llama3.1"),
}


@dataclass
class Settings:
    base_url: str
    api_key: str
    model: str
    provider: str
    search_backend: str
    timeout: int = 45
    temperature: float = 0.3
    max_tokens: int = 2048


def load_dotenv(path: str | os.PathLike = ".env") -> None:
    """Load KEY=VALUE lines from a .env file into the environment (existing vars win)."""
    p = Path(path)
    if not p.is_file():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _pick(*names: str, default: str = "") -> str:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    return default


def _search_backend() -> str:
    forced = os.environ.get("SLEUTH_SEARCH")
    if forced:
        return forced.lower()
    if os.environ.get("TAVILY_API_KEY"):
        return "tavily"
    if os.environ.get("SERPER_API_KEY"):
        return "serper"
    return "duckduckgo"


def load_settings(
    *,
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
) -> Settings:
    """Resolve settings from explicit args, then environment, then provider presets."""
    load_dotenv()

    provider = (provider or _pick("SLEUTH_PROVIDER", default="")).lower()
    base_url = base_url or _pick("SLEUTH_BASE_URL", "OPENAI_BASE_URL")
    api_key = api_key or _pick("SLEUTH_API_KEY", "OPENAI_API_KEY")

    # Infer provider from a base_url if only that was given.
    if not provider and base_url:
        for name, (url, _) in PROVIDERS.items():
            if base_url.rstrip("/").startswith(url.rstrip("/")):
                provider = name
                break
    if not provider:
        provider = "ollama" if not api_key else "openai"

    preset_url, preset_model = PROVIDERS.get(provider, PROVIDERS["openai"])
    base_url = (base_url or preset_url).rstrip("/")
    model = model or _pick("SLEUTH_MODEL") or preset_model

    # Local runtimes (Ollama, LM Studio) accept any token.
    if not api_key:
        api_key = "local" if provider == "ollama" or "localhost" in base_url else ""

    return Settings(
        base_url=base_url,
        api_key=api_key,
        model=model,
        provider=provider,
        search_backend=_search_backend(),
        timeout=int(_pick("SLEUTH_TIMEOUT", default="45")),
        temperature=float(_pick("SLEUTH_TEMPERATURE", default="0.3")),
        max_tokens=int(_pick("SLEUTH_MAX_TOKENS", default="2048")),
    )
