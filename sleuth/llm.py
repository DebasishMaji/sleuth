"""A tiny OpenAI-compatible chat client built on the standard library."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

from .config import Settings


class LLMError(RuntimeError):
    pass


class LLM:
    def __init__(self, settings: Settings):
        self.settings = settings

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        payload = {
            "model": self.settings.model,
            "messages": messages,
            "temperature": self.settings.temperature if temperature is None else temperature,
            "max_tokens": self.settings.max_tokens if max_tokens is None else max_tokens,
            "stream": False,
        }
        data = self._post("/chat/completions", payload)
        try:
            return data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"unexpected response shape: {data}") from exc

    def chat_json(self, messages: list[dict[str, str]], **kwargs: Any) -> Any:
        """Call the model and parse the first JSON value out of its reply."""
        return extract_json(self.chat(messages, **kwargs))

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = self.settings.base_url + path
        body = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.settings.api_key:
            headers["Authorization"] = f"Bearer {self.settings.api_key}"

        last_error: Exception | None = None
        for attempt in range(3):
            request = urllib.request.Request(url, data=body, headers=headers)
            try:
                with urllib.request.urlopen(request, timeout=self.settings.timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "ignore")[:500]
                # 4xx errors will not fix themselves; fail fast with a useful message.
                if 400 <= exc.code < 500 and exc.code != 429:
                    raise LLMError(f"{exc.code} from {url}: {detail}") from exc
                last_error = LLMError(f"{exc.code} from {url}: {detail}")
            except (urllib.error.URLError, TimeoutError) as exc:
                last_error = LLMError(f"could not reach {url}: {exc}")
            time.sleep(1.5 * (attempt + 1))
        raise last_error or LLMError("request failed")


def extract_json(text: str) -> Any:
    """Pull the first JSON object or array out of a model reply, tolerating stray prose."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    start = min((i for i in (text.find("{"), text.find("[")) if i != -1), default=-1)
    if start == -1:
        raise LLMError(f"no JSON found in reply: {text[:200]}")

    opener = text[start]
    closer = "}" if opener == "{" else "]"
    depth, in_string, escaped = 0, False, False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                return json.loads(text[start : i + 1])
    raise LLMError(f"unbalanced JSON in reply: {text[:200]}")
