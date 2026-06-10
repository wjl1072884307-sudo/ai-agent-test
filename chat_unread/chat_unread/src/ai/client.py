"""Claude API client wrapper with retries, timeout and cost accounting."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from tenacity import RetryError, Retrying, retry_if_exception_type, stop_after_attempt, wait_exponential


class LLMError(Exception):
    """Raised when an LLM request fails after retries."""


@dataclass(frozen=True)
class LLMResult:
    """Result returned by LLMClient.complete."""

    text: str
    model: str
    input_tokens: int
    output_tokens: int
    cost: float


MODEL_PRICING_PER_MILLION: dict[str, tuple[float, float]] = {
    "claude-3-5-sonnet": (3.0, 15.0),
    "claude-3-7-sonnet": (3.0, 15.0),
    "claude-sonnet-4": (3.0, 15.0),
    "claude-opus-4": (15.0, 75.0),
    "claude-3-opus": (15.0, 75.0),
    "claude-3-5-haiku": (0.8, 4.0),
    "claude-3-haiku": (0.25, 1.25),
}
DEFAULT_PRICING_PER_MILLION = (3.0, 15.0)


class LLMClient:
    """Unified Claude API client."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str | None = None,
        timeout: float = 30.0,
        client: Any | None = None,
        max_retries: int = 3,
        wait_multiplier: float = 0.1,
    ) -> None:
        if not api_key and client is None:
            raise LLMError("api_key is required")
        if not model:
            raise LLMError("model is required")

        self.api_key = api_key
        self.model = model
        self.base_url = base_url
        self.timeout = timeout
        self.max_retries = max_retries
        self.wait_multiplier = wait_multiplier
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.total_cost = 0.0
        self._client = client

    def complete(self, prompt: str, system: str | None = None, max_tokens: int = 1024) -> LLMResult:
        """Complete a prompt and return text, usage and request cost."""

        if not prompt:
            raise LLMError("prompt must not be empty")
        if max_tokens <= 0:
            raise LLMError("max_tokens must be positive")

        retrying = Retrying(
            stop=stop_after_attempt(self.max_retries),
            wait=wait_exponential(multiplier=self.wait_multiplier, min=0, max=2),
            retry=retry_if_exception_type(Exception),
            reraise=True,
        )

        try:
            response = retrying(self._request, prompt, system, max_tokens)
        except RetryError as exc:
            raise LLMError("LLM request failed after retries") from exc.last_attempt.exception()
        except TimeoutError as exc:
            raise LLMError("LLM request timed out") from exc
        except Exception as exc:
            raise LLMError("LLM request failed after retries") from exc

        return self._result_from_response(response)

    def _request(self, prompt: str, system: str | None, max_tokens: int) -> Any:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
            "timeout": self.timeout,
        }
        if system:
            kwargs["system"] = system

        return self._get_client().messages.create(**kwargs)

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client

        try:
            from anthropic import Anthropic
        except ImportError as exc:
            raise LLMError("anthropic is required for LLMClient") from exc

        kwargs: dict[str, Any] = {"api_key": self.api_key}
        if self.base_url:
            kwargs["base_url"] = self.base_url
        self._client = Anthropic(**kwargs)
        return self._client

    def _result_from_response(self, response: Any) -> LLMResult:
        text = _extract_text(response)
        model = getattr(response, "model", None) or self.model
        input_tokens, output_tokens = _extract_usage(response)
        cost = _calculate_cost(model, input_tokens, output_tokens)

        self.total_input_tokens += input_tokens
        self.total_output_tokens += output_tokens
        self.total_cost += cost

        return LLMResult(
            text=text,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost=cost,
        )


def _extract_text(response: Any) -> str:
    content = getattr(response, "content", None)
    if content is None and isinstance(response, dict):
        content = response.get("content")
    if content is None:
        return ""

    pieces = []
    for item in content:
        text = getattr(item, "text", None)
        if text is None and isinstance(item, dict):
            text = item.get("text")
        if text:
            pieces.append(str(text))
    return "".join(pieces)


def _extract_usage(response: Any) -> tuple[int, int]:
    usage = getattr(response, "usage", None)
    if usage is None and isinstance(response, dict):
        usage = response.get("usage")
    if usage is None:
        return 0, 0

    if isinstance(usage, dict):
        return int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))
    return int(getattr(usage, "input_tokens", 0)), int(getattr(usage, "output_tokens", 0))


def _calculate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    input_rate, output_rate = _pricing_for_model(model)
    return (input_tokens * input_rate + output_tokens * output_rate) / 1_000_000


def _pricing_for_model(model: str) -> tuple[float, float]:
    normalized = model.lower()
    for prefix, pricing in MODEL_PRICING_PER_MILLION.items():
        if prefix in normalized:
            return pricing
    return DEFAULT_PRICING_PER_MILLION
