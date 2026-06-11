from __future__ import annotations

import json
from typing import Any

from src.llm.client import LLMClient
from src.memory.prompts import build_memory_update_prompt
from src.storage.repositories import Repository


class CandidateMemoryService:
    def __init__(self, repository: Repository, llm_client: LLMClient | None = None) -> None:
        self.repository = repository
        self.llm_client = llm_client

    def get_memory(self, candidate_id: int, job_id: int) -> dict[str, Any] | None:
        return self.repository.get_candidate_memory(candidate_id, job_id)

    def get_memory_context(self, candidate_id: int, job_id: int) -> str:
        memory = self.get_memory(candidate_id, job_id)
        if memory is None:
            return ""

        parts = [
            memory.get("summary"),
            memory.get("concerns"),
            memory.get("next_actions"),
        ]
        return "\n".join(str(part) for part in parts if part)

    def update_memory(
        self,
        candidate_id: int,
        job_id: int,
        summary_delta: str | None = None,
        profile_updates: dict[str, Any] | str | None = None,
        concerns: str | None = None,
        next_actions: str | None = None,
        last_conversation_id: int | None = None,
    ) -> dict[str, Any]:
        current = self.get_memory(candidate_id, job_id)
        summary = self._merge_summary(current, summary_delta)
        profile_json = self._merge_profile_json(current, profile_updates)

        return self.repository.upsert_candidate_memory(
            candidate_id=candidate_id,
            job_id=job_id,
            summary=summary,
            profile_json=profile_json,
            concerns=concerns if concerns is not None else self._current_value(current, "concerns"),
            next_actions=next_actions if next_actions is not None else self._current_value(current, "next_actions"),
            last_conversation_id=(
                last_conversation_id
                if last_conversation_id is not None
                else self._current_value(current, "last_conversation_id")
            ),
        )

    def update_from_llm_response(
        self,
        candidate_id: int,
        job_id: int,
        llm_response: str,
        last_conversation_id: int | None = None,
    ) -> dict[str, Any]:
        payload = self._parse_json(llm_response)
        updates = payload.get("memory_updates", payload)

        profile_updates = updates.get("profile_json") or updates.get("profile_updates")
        if profile_updates is None and payload.get("intent"):
            profile_updates = {"last_intent": payload["intent"]}

        return self.update_memory(
            candidate_id=candidate_id,
            job_id=job_id,
            summary_delta=updates.get("summary_delta") or updates.get("summary"),
            profile_updates=profile_updates,
            concerns=updates.get("concerns"),
            next_actions=updates.get("next_actions"),
            last_conversation_id=last_conversation_id,
        )

    def generate_summary(
        self,
        candidate_id: int,
        job_id: int,
        recent_conversations: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if self.llm_client is None:
            raise RuntimeError("llm_client is required to generate memory summary")

        prompt = build_memory_update_prompt(
            existing_memory=self.get_memory(candidate_id, job_id),
            recent_conversations=recent_conversations,
        )
        response = self.llm_client.generate(prompt)
        return self.update_from_llm_response(candidate_id, job_id, response)

    @staticmethod
    def _parse_json(raw_response: str) -> dict[str, Any]:
        try:
            data = json.loads(raw_response)
        except json.JSONDecodeError:
            return {"memory_updates": {"summary_delta": raw_response}}

        if not isinstance(data, dict):
            return {"memory_updates": {"summary_delta": str(data)}}
        return data

    @staticmethod
    def _merge_summary(current: dict[str, Any] | None, summary_delta: str | None) -> str:
        existing_summary = CandidateMemoryService._current_value(current, "summary") or ""
        if not summary_delta:
            return existing_summary
        if not existing_summary:
            return summary_delta
        if summary_delta in existing_summary:
            return existing_summary
        return f"{existing_summary}\n{summary_delta}"

    @staticmethod
    def _merge_profile_json(
        current: dict[str, Any] | None,
        profile_updates: dict[str, Any] | str | None,
    ) -> str:
        profile = CandidateMemoryService._load_profile(CandidateMemoryService._current_value(current, "profile_json"))

        if isinstance(profile_updates, str):
            parsed_updates = CandidateMemoryService._load_profile(profile_updates)
        else:
            parsed_updates = profile_updates or {}

        profile.update(parsed_updates)
        return json.dumps(profile, ensure_ascii=False, sort_keys=True)

    @staticmethod
    def _load_profile(raw_profile: Any) -> dict[str, Any]:
        if not raw_profile:
            return {}
        if isinstance(raw_profile, dict):
            return raw_profile
        try:
            parsed = json.loads(str(raw_profile))
        except json.JSONDecodeError:
            return {"raw": str(raw_profile)}
        return parsed if isinstance(parsed, dict) else {"raw": parsed}

    @staticmethod
    def _current_value(current: dict[str, Any] | None, key: str) -> Any:
        if current is None:
            return None
        return current.get(key)

