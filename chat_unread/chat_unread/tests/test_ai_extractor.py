from dataclasses import dataclass
from pathlib import Path

import pytest

from src.ai.client import LLMError, LLMResult
from src.ai.extractor import CandidateExtractor


@dataclass
class FakeLLM:
    response: str | None = None
    error: Exception | None = None

    def __post_init__(self):
        self.calls = []

    def complete(self, prompt: str, system: str | None = None, max_tokens: int = 512) -> LLMResult:
        self.calls.append({"prompt": prompt, "system": system, "max_tokens": max_tokens})
        if self.error is not None:
            raise self.error
        return LLMResult(
            text=self.response or "{}",
            model="fake",
            input_tokens=10,
            output_tokens=5,
            cost=0.0,
        )


def test_rule_extracts_phone_email_and_experience() -> None:
    text = "候选人 Alice，5年 Java，电话 138 0000 1234，邮箱 alice@example.com"

    candidate = CandidateExtractor().extract(text)

    assert candidate.contact == "13800001234 / alice@example.com"
    assert candidate.experience == "5年"
    assert candidate.raw_ocr == text
    assert candidate.extracted_by == "rule"


def test_rule_extracts_from_text_fixture() -> None:
    text = Path("tests/fixtures/candidate_ocr.txt").read_text(encoding="utf-8")

    candidate = CandidateExtractor().extract(text)

    assert candidate.contact == "13800001234 / alice@example.com"
    assert candidate.experience == "5years"
    assert candidate.raw_ocr == text.strip()
    assert candidate.extracted_by == "rule"


def test_llm_mock_returns_structured_fields() -> None:
    llm = FakeLLM(
        response=(
            '{"name":"Alice","position":"Java backend","experience":"5 years",'
            '"contact":"alice@example.com","expectation":"remote","extra":{"city":"Shanghai"}}'
        )
    )

    candidate = CandidateExtractor(llm).extract("Alice is looking for Java backend remote role")

    assert candidate.name == "Alice"
    assert candidate.position == "Java backend"
    assert candidate.experience == "5 years"
    assert candidate.contact == "alice@example.com"
    assert candidate.expectation == "remote"
    assert candidate.extra == {"city": "Shanghai"}
    assert candidate.extracted_by == "llm"
    assert len(llm.calls) == 1


def test_rule_results_take_priority_over_llm_fields() -> None:
    llm = FakeLLM(
        response=(
            '{"name":"Alice","position":"Backend","experience":"3 years",'
            '"contact":"wrong@example.com","expectation":"onsite","extra":{"source":"llm"}}'
        )
    )
    text = "Alice Backend 7年 电话 13900001111 alice@example.com"

    candidate = CandidateExtractor(llm).extract(text)

    assert candidate.name == "Alice"
    assert candidate.position == "Backend"
    assert candidate.experience == "7年"
    assert candidate.contact == "13900001111 / alice@example.com"
    assert candidate.expectation == "onsite"
    assert candidate.extra == {"source": "llm"}
    assert candidate.extracted_by == "mixed"


def test_llm_failure_returns_rule_result_only() -> None:
    llm = FakeLLM(error=LLMError("failed"))
    text = "电话 13800001234，3年经验"

    candidate = CandidateExtractor(llm).extract(text)

    assert candidate.contact == "13800001234"
    assert candidate.experience == "3年"
    assert candidate.name is None
    assert candidate.extracted_by == "rule"


def test_invalid_llm_json_falls_back_to_rule_result() -> None:
    llm = FakeLLM(response="not json")

    candidate = CandidateExtractor(llm).extract("phone 13800001234")

    assert candidate.contact == "13800001234"
    assert candidate.extracted_by == "rule"
