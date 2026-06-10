from dataclasses import dataclass

import pytest

from src.ai.client import LLMClient, LLMError, LLMResult


@dataclass
class FakeTextBlock:
    text: str


@dataclass
class FakeUsage:
    input_tokens: int
    output_tokens: int


@dataclass
class FakeResponse:
    text: str
    model: str = "claude-3-5-sonnet-latest"
    input_tokens: int = 1000
    output_tokens: int = 100

    @property
    def content(self):
        return [FakeTextBlock(self.text)]

    @property
    def usage(self):
        return FakeUsage(self.input_tokens, self.output_tokens)


class FakeMessages:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class FakeClient:
    def __init__(self, outcomes):
        self.messages = FakeMessages(outcomes)


def test_complete_returns_result_tokens_and_cost() -> None:
    fake = FakeClient([FakeResponse("hello")])
    client = LLMClient(api_key="test", model="claude-3-5-sonnet-latest", client=fake)

    result = client.complete("Hi", system="You are helpful", max_tokens=128)

    assert isinstance(result, LLMResult)
    assert result.text == "hello"
    assert result.input_tokens == 1000
    assert result.output_tokens == 100
    assert result.cost == pytest.approx(0.0045)
    assert client.total_cost == pytest.approx(0.0045)
    assert fake.messages.calls[0]["model"] == "claude-3-5-sonnet-latest"
    assert fake.messages.calls[0]["max_tokens"] == 128
    assert fake.messages.calls[0]["system"] == "You are helpful"
    assert fake.messages.calls[0]["messages"] == [{"role": "user", "content": "Hi"}]


def test_complete_retries_and_succeeds() -> None:
    fake = FakeClient([RuntimeError("rate limited"), RuntimeError("still limited"), FakeResponse("ok")])
    client = LLMClient(
        api_key="test",
        model="claude-3-5-sonnet-latest",
        client=fake,
        wait_multiplier=0,
    )

    result = client.complete("Retry please")

    assert result.text == "ok"
    assert len(fake.messages.calls) == 3


def test_complete_timeout_raises_llm_error_after_retries() -> None:
    fake = FakeClient([TimeoutError("slow"), TimeoutError("slow"), TimeoutError("slow")])
    client = LLMClient(
        api_key="test",
        model="claude-3-5-sonnet-latest",
        client=fake,
        timeout=0.01,
        wait_multiplier=0,
    )

    with pytest.raises(LLMError, match="timed out"):
        client.complete("Hello")

    assert len(fake.messages.calls) == 3


def test_cost_accumulates_across_calls() -> None:
    fake = FakeClient(
        [
            FakeResponse("one", input_tokens=100, output_tokens=10),
            FakeResponse("two", input_tokens=200, output_tokens=20),
        ]
    )
    client = LLMClient(api_key="test", model="claude-3-5-sonnet-latest", client=fake)

    first = client.complete("one")
    second = client.complete("two")

    assert first.cost == pytest.approx(0.00045)
    assert second.cost == pytest.approx(0.0009)
    assert client.total_input_tokens == 300
    assert client.total_output_tokens == 30
    assert client.total_cost == pytest.approx(0.00135)


def test_prompt_validation_raises_llm_error_without_api_call() -> None:
    fake = FakeClient([])
    client = LLMClient(api_key="test", model="claude-3-5-sonnet-latest", client=fake)

    with pytest.raises(LLMError, match="prompt"):
        client.complete("")

    assert fake.messages.calls == []
