"""Conversation summarization helpers."""

from __future__ import annotations

from collections.abc import Sequence

from src.ai.client import LLMClient, LLMError
from src.models.contracts import Summary


class SummarizerError(Exception):
    """Raised when conversation summarization fails."""


class ConversationSummarizer:
    """Summarize OCR message text with an optional LLM fallback."""

    def __init__(
        self,
        llm_client: LLMClient | None = None,
        *,
        model: str = "local-fallback",
        max_tokens: int = 256,
        local_limit: int = 160,
    ) -> None:
        self.llm_client = llm_client
        self.model = model
        self.max_tokens = max_tokens
        self.local_limit = local_limit

    def summarize(self, messages: Sequence[str]) -> Summary:
        """Return a short summary for conversation messages."""

        cleaned = [message.strip() for message in messages if message and message.strip()]
        if not cleaned:
            return Summary(text="", model=self.model)

        if self.llm_client is None:
            return Summary(text=_local_summary(cleaned, self.local_limit), model=self.model)

        try:
            result = self.llm_client.complete(
                _build_prompt(cleaned),
                system=_SYSTEM_PROMPT,
                max_tokens=self.max_tokens,
            )
        except LLMError as exc:
            raise SummarizerError("LLM summarization failed") from exc

        text = result.text.strip()
        if not text:
            return Summary(text=_local_summary(cleaned, self.local_limit), model=self.model)
        return Summary(text=text, model=result.model)


_SYSTEM_PROMPT = (
    "Summarize the conversation for a recruiter. Return only a concise plain-text "
    "summary with candidate intent, key facts, and next action when available."
)


def _build_prompt(messages: Sequence[str]) -> str:
    joined = "\n".join(f"- {message}" for message in messages)
    return f"Conversation messages:\n{joined}\n\nSummary:"


def _local_summary(messages: Sequence[str], limit: int) -> str:
    text = " ".join(messages)
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 3)].rstrip() + "..."
