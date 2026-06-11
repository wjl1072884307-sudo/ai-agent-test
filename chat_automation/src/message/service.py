from __future__ import annotations

from src.message.schemas import ALLOWED_ROLES, MessageCreate, MessageRole
from src.storage.repositories import Repository


class MessageValidationError(ValueError):
    """Raised when a message cannot be saved."""


class MessageService:
    def __init__(self, repository: Repository) -> None:
        self.repository = repository

    def save_candidate_message(
        self,
        candidate_id: int,
        job_id: int,
        content: str,
    ) -> dict:
        return self.save_message(
            MessageCreate(
                candidate_id=candidate_id,
                job_id=job_id,
                role=MessageRole.CANDIDATE.value,
                content=content,
            )
        )

    def save_ai_reply(
        self,
        candidate_id: int,
        job_id: int,
        content: str,
        message_type: str = "normal",
        llm_provider: str | None = None,
        prompt_version: str | None = None,
    ) -> dict:
        return self.save_message(
            MessageCreate(
                candidate_id=candidate_id,
                job_id=job_id,
                role=MessageRole.ASSISTANT.value,
                content=content,
                message_type=message_type,
                llm_provider=llm_provider,
                prompt_version=prompt_version,
            )
        )

    def save_message(self, message: MessageCreate) -> dict:
        self._validate_message(message)
        return self.repository.add_conversation(
            candidate_id=message.candidate_id,
            job_id=message.job_id,
            role=message.role,
            content=message.content.strip(),
            message_type=message.message_type,
            llm_provider=message.llm_provider,
            prompt_version=message.prompt_version,
        )

    def get_recent_messages(
        self,
        candidate_id: int,
        job_id: int,
        limit: int = 20,
        chronological: bool = True,
    ) -> list[dict]:
        if limit <= 0:
            raise MessageValidationError("limit must be greater than 0")

        messages = self.repository.list_conversations(
            candidate_id=candidate_id,
            job_id=job_id,
            limit=limit,
        )
        if chronological:
            return list(reversed(messages))
        return messages

    @staticmethod
    def _validate_message(message: MessageCreate) -> None:
        if message.role not in ALLOWED_ROLES:
            allowed = ", ".join(sorted(ALLOWED_ROLES))
            raise MessageValidationError(f"Invalid message role: {message.role}. Allowed roles: {allowed}")

        if not message.content or not message.content.strip():
            raise MessageValidationError("Message content cannot be empty")

