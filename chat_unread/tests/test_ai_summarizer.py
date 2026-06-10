from dataclasses import dataclass
from pathlib import Path

import pytest

from src.ai.client import LLMError, LLMResult
from src.ai.summarizer import ConversationSummarizer, SummarizerError


@dataclass
class FakeLLM:
    response: str = "Candidate is interested."
    error: Exception | None = None

    def __post_init__(self):
        self.calls = []

    def complete(self, prompt: str, system: str | None = None, max_tokens: int = 512) -> LLMResult:
        self.calls.append({"prompt": prompt, "system": system, "max_tokens": max_tokens})
        if self.error is not None:
            raise self.error
        return LLMResult(
            text=self.response,
            model="fake-summary",
            input_tokens=12,
            output_tokens=5,
            cost=0.0,
        )


def test_local_summarizer_uses_fixture_text_and_truncates() -> None:
    messages = Path("tests/fixtures/conversation_ocr.txt").read_text(encoding="utf-8").splitlines()

    summary = ConversationSummarizer(local_limit=48).summarize(messages)

    assert summary.model == "local-fallback"
    assert summary.text.endswith("...")
    assert len(summary.text) <= 48


def test_empty_messages_return_empty_summary() -> None:
    summary = ConversationSummarizer().summarize(["", "   "])

    assert summary.text == ""
    assert summary.model == "local-fallback"


def test_llm_summarizer_returns_model_result() -> None:
    llm = FakeLLM(response="Alice has 5 years experience and will send a resume.")

    summary = ConversationSummarizer(llm, max_tokens=64).summarize(["Alice: I have 5 years."])

    assert summary.text == "Alice has 5 years experience and will send a resume."
    assert summary.model == "fake-summary"
    assert llm.calls[0]["max_tokens"] == 64
    assert "Alice: I have 5 years." in llm.calls[0]["prompt"]


def test_llm_error_is_wrapped() -> None:
    llm = FakeLLM(error=LLMError("timeout"))

    with pytest.raises(SummarizerError, match="LLM summarization failed"):
        ConversationSummarizer(llm).summarize(["hello"])
