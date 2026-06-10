"""Candidate information extraction from OCR text."""

from __future__ import annotations

import json
import re
from typing import Any

from src.ai.client import LLMClient, LLMError
from src.models.contracts import Candidate


PHONE_RE = re.compile(r"(?<!\d)(?:\+?86[-\s]?)?1[3-9]\d[-\s]?\d{4}[-\s]?\d{4}(?!\d)")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
EXPERIENCE_RE = re.compile(
    r"(?P<value>(?:\d{1,2}(?:\.\d)?\s*(?:年|years?|yrs?)\+?)|(?:[一二三四五六七八九十]{1,3}\s*年))",
    re.IGNORECASE,
)


class CandidateExtractor:
    """Extract structured candidate fields from OCR text."""

    def __init__(self, llm_client: LLMClient | None = None, *, max_tokens: int = 512) -> None:
        self.llm_client = llm_client
        self.max_tokens = max_tokens

    def extract(self, ocr_text: str) -> Candidate:
        """Extract candidate fields, preferring deterministic rule results."""

        raw_text = (ocr_text or "").strip()
        rule_data = self._extract_by_rule(raw_text)
        if self.llm_client is None or not raw_text:
            return _candidate_from_data(rule_data, raw_text, extracted_by="rule")

        try:
            llm_data = self._extract_by_llm(raw_text)
        except LLMError:
            return _candidate_from_data(rule_data, raw_text, extracted_by="rule")

        merged = _merge_data(rule_data, llm_data)
        extracted_by = "mixed" if rule_data and llm_data else "llm"
        return _candidate_from_data(merged, raw_text, extracted_by=extracted_by)

    def _extract_by_rule(self, text: str) -> dict[str, Any]:
        data: dict[str, Any] = {}

        contacts = []
        phone = PHONE_RE.search(text)
        if phone:
            contacts.append(_normalize_phone(phone.group(0)))

        email = EMAIL_RE.search(text)
        if email:
            contacts.append(email.group(0))

        if contacts:
            data["contact"] = " / ".join(contacts)

        experience = EXPERIENCE_RE.search(text)
        if experience:
            data["experience"] = re.sub(r"\s+", "", experience.group("value"))

        return data

    def _extract_by_llm(self, text: str) -> dict[str, Any]:
        prompt = _build_prompt(text)
        result = self.llm_client.complete(prompt, system=_SYSTEM_PROMPT, max_tokens=self.max_tokens)
        return _parse_llm_json(result.text)


_SYSTEM_PROMPT = (
    "你是候选人信息抽取助手。只返回 JSON，不要返回 Markdown。"
    "字段限定为 name, position, experience, contact, expectation, extra。"
)


def _build_prompt(text: str) -> str:
    return (
        "从以下 OCR 文本中提取候选人信息。"
        "无法确定的字段填 null，其他补充信息放入 extra 对象。\n\n"
        f"OCR文本:\n{text}\n\n"
        "返回 JSON 示例: "
        '{"name": null, "position": null, "experience": null, '
        '"contact": null, "expectation": null, "extra": {}}'
    )


def _parse_llm_json(text: str) -> dict[str, Any]:
    payload = text.strip()
    if payload.startswith("```"):
        payload = re.sub(r"^```(?:json)?", "", payload).strip()
        payload = re.sub(r"```$", "", payload).strip()

    try:
        decoded = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise LLMError("LLM returned invalid JSON") from exc

    if not isinstance(decoded, dict):
        raise LLMError("LLM JSON must be an object")

    allowed = {"name", "position", "experience", "contact", "expectation", "extra"}
    return {key: value for key, value in decoded.items() if key in allowed and value not in ("", None)}


def _merge_data(rule_data: dict[str, Any], llm_data: dict[str, Any]) -> dict[str, Any]:
    merged = dict(llm_data)
    merged.update({key: value for key, value in rule_data.items() if value})

    extra = {}
    if isinstance(llm_data.get("extra"), dict):
        extra.update(llm_data["extra"])
    if isinstance(rule_data.get("extra"), dict):
        extra.update(rule_data["extra"])
    if extra:
        merged["extra"] = extra
    elif "extra" in merged and not isinstance(merged["extra"], dict):
        merged["extra"] = {"value": merged["extra"]}
    return merged


def _candidate_from_data(data: dict[str, Any], raw_ocr: str, *, extracted_by: str) -> Candidate:
    extra = data.get("extra")
    if extra is None:
        extra = {}
    elif not isinstance(extra, dict):
        extra = {"value": extra}

    return Candidate(
        name=_optional_str(data.get("name")),
        position=_optional_str(data.get("position")),
        experience=_optional_str(data.get("experience")),
        contact=_optional_str(data.get("contact")),
        expectation=_optional_str(data.get("expectation")),
        extra=extra,
        raw_ocr=raw_ocr,
        extracted_by=extracted_by,
    )


def _normalize_phone(value: str) -> str:
    return re.sub(r"\D", "", value)


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
