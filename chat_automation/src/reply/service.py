from __future__ import annotations

from src.job_agent.service import JobAgentService
from src.llm.client import LLMClient
from src.message.service import MessageService
from src.reply.prompts import (
    build_follow_up_prompt,
    build_reply_prompt,
    build_summary_prompt,
)
from src.storage.repositories import Repository


class ReplyGenerator:
    def __init__(
        self,
        repository: Repository,
        job_agent_service: JobAgentService,
        message_service: MessageService,
        llm_client: LLMClient,
    ) -> None:
        self.repository = repository
        self.job_agent_service = job_agent_service
        self.message_service = message_service
        self.llm_client = llm_client

    def build_job_reply_prompt(
        self,
        candidate_id: int,
        job_id: int,
        current_message: str,
        recent_limit: int = 10,
    ) -> str:
        job = self._get_job(job_id)
        agent = self.job_agent_service.get_active_agent(job_id, create_if_missing=True)
        memory = self._get_memory_text(candidate_id, job_id)
        recent_messages = self.message_service.get_recent_messages(candidate_id, job_id, limit=recent_limit)

        return build_reply_prompt(
            job=job,
            agent=agent,
            candidate_memory=memory,
            recent_conversations=recent_messages,
            current_message=current_message,
        )

    def build_follow_up_prompt(
        self,
        candidate_id: int,
        job_id: int,
        last_conversation: dict,
    ) -> str:
        job = self._get_job(job_id)
        agent = self.job_agent_service.get_active_agent(job_id, create_if_missing=True)
        memory = self._get_memory_text(candidate_id, job_id)

        return build_follow_up_prompt(
            job=job,
            agent=agent,
            candidate_memory=memory,
            last_conversation=last_conversation,
        )

    def build_summary_prompt(
        self,
        candidate_id: int,
        job_id: int,
        recent_limit: int = 50,
    ) -> str:
        job = self._get_job(job_id)
        memory = self._get_memory_text(candidate_id, job_id)
        conversations = self.message_service.get_recent_messages(candidate_id, job_id, limit=recent_limit)

        return build_summary_prompt(
            job=job,
            candidate_memory=memory,
            conversation_history=conversations,
        )

    def generate_reply(self, candidate_id: int, job_id: int, current_message: str) -> str:
        prompt = self.build_job_reply_prompt(candidate_id, job_id, current_message)
        return self.llm_client.generate(prompt)

    def generate_follow_up(self, candidate_id: int, job_id: int, last_conversation: dict) -> str:
        prompt = self.build_follow_up_prompt(candidate_id, job_id, last_conversation)
        return self.llm_client.generate(prompt)

    def generate_summary(self, candidate_id: int, job_id: int) -> str:
        prompt = self.build_summary_prompt(candidate_id, job_id)
        return self.llm_client.generate(prompt)

    def _get_job(self, job_id: int) -> dict:
        job = self.repository.get_job(job_id)
        if job is None:
            raise ValueError(f"Job {job_id} does not exist")
        return job

    def _get_memory_text(self, candidate_id: int, job_id: int) -> str:
        memory = self.repository.get_candidate_memory(candidate_id, job_id)
        if memory is None:
            return ""

        parts = [
            memory.get("summary"),
            memory.get("concerns"),
            memory.get("next_actions"),
        ]
        return "\n".join(str(part) for part in parts if part)

