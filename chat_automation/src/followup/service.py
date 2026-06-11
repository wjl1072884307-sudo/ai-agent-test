from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from src.message.service import MessageService
from src.reply.service import ReplyGenerator
from src.storage.repositories import Repository


FOLLOW_UP_PROMPT_VERSION = "follow-up-v1"
DEFAULT_FOLLOW_UP_INTERVAL_HOURS = 24
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass(frozen=True)
class FollowUpResult:
    status: str
    task: dict[str, Any]
    assistant_message: dict[str, Any] | None = None
    generated_message: str | None = None


class FollowUpService:
    def __init__(
        self,
        repository: Repository,
        reply_generator: ReplyGenerator,
        message_service: MessageService,
    ) -> None:
        self.repository = repository
        self.reply_generator = reply_generator
        self.message_service = message_service

    def create_task_for_ai_reply(
        self,
        candidate_id: int,
        job_id: int,
        conversation_id: int,
        now: datetime | None = None,
        interval_hours: int | None = None,
    ) -> dict[str, Any]:
        conversation = self.repository.get_conversation(conversation_id)
        if conversation is None:
            raise ValueError(f"Conversation {conversation_id} does not exist")
        if conversation["role"] != "assistant":
            raise ValueError("Follow-up tasks must be based on an assistant message")

        due_at = self._format_datetime(
            (now or datetime.now()) + timedelta(hours=self._resolve_interval(job_id, interval_hours))
        )
        return self.repository.create_follow_up_task(
            candidate_id=candidate_id,
            job_id=job_id,
            conversation_id=conversation_id,
            due_at=due_at,
            status="pending",
        )

    def get_due_tasks(self, now: datetime | None = None) -> list[dict[str, Any]]:
        return self.repository.list_due_follow_up_tasks(self._format_datetime(now or datetime.now()))

    def cancel_task(self, task_id: int, now: datetime | None = None) -> dict[str, Any]:
        task = self.repository.update_follow_up_task(
            task_id=task_id,
            status="cancelled",
            last_checked_at=self._format_datetime(now or datetime.now()),
        )
        if task is None:
            raise ValueError(f"Follow-up task {task_id} does not exist")
        return task

    def process_due_task(self, task_id: int, now: datetime | None = None) -> FollowUpResult:
        checked_at = now or datetime.now()
        task = self.repository.get_follow_up_task(task_id)
        if task is None:
            raise ValueError(f"Follow-up task {task_id} does not exist")
        if task["status"] != "pending":
            return FollowUpResult(status=task["status"], task=task)

        if self._candidate_has_replied(task):
            cancelled_task = self.repository.update_follow_up_task(
                task_id=task_id,
                status="cancelled",
                last_checked_at=self._format_datetime(checked_at),
            )
            return FollowUpResult(status="cancelled", task=cancelled_task)

        last_conversation = self.repository.get_conversation(task["conversation_id"])
        if last_conversation is None:
            failed_task = self.repository.update_follow_up_task(
                task_id=task_id,
                status="failed",
                last_checked_at=self._format_datetime(checked_at),
            )
            return FollowUpResult(status="failed", task=failed_task)

        llm_response = self.reply_generator.generate_follow_up(
            candidate_id=task["candidate_id"],
            job_id=task["job_id"],
            last_conversation=last_conversation,
        )
        generated_message = extract_follow_up_message(llm_response)
        assistant_message = self.message_service.save_ai_reply(
            candidate_id=task["candidate_id"],
            job_id=task["job_id"],
            content=generated_message,
            message_type="follow_up",
            llm_provider=self.reply_generator.llm_client.provider.provider_name,
            prompt_version=FOLLOW_UP_PROMPT_VERSION,
        )
        done_task = self.repository.update_follow_up_task(
            task_id=task_id,
            status="done",
            last_checked_at=self._format_datetime(checked_at),
            generated_message=generated_message,
        )
        return FollowUpResult(
            status="done",
            task=done_task,
            assistant_message=assistant_message,
            generated_message=generated_message,
        )

    def process_due_tasks(self, now: datetime | None = None) -> list[FollowUpResult]:
        return [self.process_due_task(task["id"], now=now) for task in self.get_due_tasks(now=now)]

    def _candidate_has_replied(self, task: dict[str, Any]) -> bool:
        conversation_id = task.get("conversation_id")
        if conversation_id is None:
            return False
        return self.repository.has_candidate_message_after(
            candidate_id=task["candidate_id"],
            job_id=task["job_id"],
            conversation_id=conversation_id,
        )

    def _resolve_interval(self, job_id: int, interval_hours: int | None) -> int:
        if interval_hours is not None:
            if interval_hours <= 0:
                raise ValueError("interval_hours must be greater than 0")
            return interval_hours

        agent = self.repository.get_active_job_agent(job_id)
        if agent is not None and agent.get("follow_up_interval_hours"):
            return int(agent["follow_up_interval_hours"])
        return DEFAULT_FOLLOW_UP_INTERVAL_HOURS

    @staticmethod
    def _format_datetime(value: datetime) -> str:
        return value.strftime(DATETIME_FORMAT)


def extract_follow_up_message(llm_response: str) -> str:
    try:
        payload = json.loads(llm_response)
    except json.JSONDecodeError:
        return llm_response.strip()

    if not isinstance(payload, dict):
        return str(payload)

    message = payload.get("follow_up_message") or payload.get("reply") or payload.get("summary")
    if not message:
        return llm_response.strip()
    return str(message).strip()

