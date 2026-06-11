from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from src.job_agent.service import JobAgentService
from src.llm.client import LLMClient
from src.memory.service import CandidateMemoryService
from src.message.service import MessageService
from src.reply.prompts import PROMPT_VERSION
from src.reply.service import ReplyGenerator
from src.storage.repositories import Repository


@dataclass(frozen=True)
class AutoReplyResult:
    reply: str
    candidate_message: dict[str, Any]
    assistant_message: dict[str, Any]
    candidate_memory: dict[str, Any]
    llm_response: str


class RecruitmentAutoReplyApp:
    def __init__(
        self,
        repository: Repository,
        message_service: MessageService,
        job_agent_service: JobAgentService,
        memory_service: CandidateMemoryService,
        reply_generator: ReplyGenerator,
        llm_client: LLMClient,
    ) -> None:
        self.repository = repository
        self.message_service = message_service
        self.job_agent_service = job_agent_service
        self.memory_service = memory_service
        self.reply_generator = reply_generator
        self.llm_client = llm_client

    @classmethod
    def create(
        cls,
        repository: Repository,
        llm_client: LLMClient | None = None,
    ) -> "RecruitmentAutoReplyApp":
        llm_client = llm_client or LLMClient.from_settings()
        message_service = MessageService(repository)
        job_agent_service = JobAgentService(repository)
        memory_service = CandidateMemoryService(repository, llm_client)
        reply_generator = ReplyGenerator(
            repository=repository,
            job_agent_service=job_agent_service,
            message_service=message_service,
            llm_client=llm_client,
        )
        return cls(
            repository=repository,
            message_service=message_service,
            job_agent_service=job_agent_service,
            memory_service=memory_service,
            reply_generator=reply_generator,
            llm_client=llm_client,
        )

    def handle_candidate_message(
        self,
        candidate_id: int,
        job_id: int,
        message: str,
    ) -> AutoReplyResult:
        self._ensure_candidate_and_job(candidate_id, job_id)
        self.job_agent_service.get_active_agent(job_id, create_if_missing=True)

        candidate_message = self.message_service.save_candidate_message(
            candidate_id=candidate_id,
            job_id=job_id,
            content=message,
        )
        llm_response = self.reply_generator.generate_reply(
            candidate_id=candidate_id,
            job_id=job_id,
            current_message=message,
        )
        reply_text = extract_reply_text(llm_response)
        assistant_message = self.message_service.save_ai_reply(
            candidate_id=candidate_id,
            job_id=job_id,
            content=reply_text,
            llm_provider=self.llm_client.provider.provider_name,
            prompt_version=PROMPT_VERSION,
        )
        candidate_memory = self.memory_service.update_from_llm_response(
            candidate_id=candidate_id,
            job_id=job_id,
            llm_response=llm_response,
            last_conversation_id=assistant_message["id"],
        )

        return AutoReplyResult(
            reply=reply_text,
            candidate_message=candidate_message,
            assistant_message=assistant_message,
            candidate_memory=candidate_memory,
            llm_response=llm_response,
        )

    def _ensure_candidate_and_job(self, candidate_id: int, job_id: int) -> None:
        if self.repository.get_candidate(candidate_id) is None:
            raise ValueError(f"Candidate {candidate_id} does not exist")
        if self.repository.get_job(job_id) is None:
            raise ValueError(f"Job {job_id} does not exist")


def extract_reply_text(llm_response: str) -> str:
    try:
        payload = json.loads(llm_response)
    except json.JSONDecodeError:
        return llm_response.strip()

    if not isinstance(payload, dict):
        return str(payload)

    reply = payload.get("reply") or payload.get("follow_up_message") or payload.get("summary")
    if not reply:
        return llm_response.strip()
    return str(reply).strip()

