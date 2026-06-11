from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass


class LLMProviderError(RuntimeError):
    """Raised when an LLM provider cannot generate a response."""


class ProviderNotImplementedError(LLMProviderError):
    """Raised for provider skeletons that are intentionally not wired yet."""


@dataclass(frozen=True)
class ProviderConfig:
    provider: str
    api_key: str
    model: str


class OpenAIProvider:
    provider_name = "openai"

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config

    def generate(self, prompt: str, **_: object) -> str:
        if not self.config.api_key:
            raise LLMProviderError("OPENAI_API_KEY is required when LLM_PROVIDER=openai")
        raise ProviderNotImplementedError(
            "OpenAI provider is not implemented in this MVP step. Use LLM_PROVIDER=mock for local demo."
        )


class DeepSeekProvider:
    provider_name = "deepseek"

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config

    def generate(self, prompt: str, **_: object) -> str:
        if not self.config.api_key:
            raise LLMProviderError("DEEPSEEK_API_KEY is required when LLM_PROVIDER=deepseek")

        payload = {
            "model": self.config.model or "deepseek-v4-flash",
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
            "response_format": {"type": "json_object"},
        }
        request = urllib.request.Request(
            url="https://api.deepseek.com/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            error_body = exc.read().decode("utf-8", errors="replace")
            raise LLMProviderError(f"DeepSeek API request failed: HTTP {exc.code}: {error_body}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise LLMProviderError(f"DeepSeek API request failed: {exc}") from exc

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError(f"DeepSeek API returned an unexpected response: {data}") from exc

        if not content:
            raise LLMProviderError("DeepSeek API returned an empty response")
        return content
