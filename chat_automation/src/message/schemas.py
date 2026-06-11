from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class MessageRole(str, Enum):
    CANDIDATE = "candidate"
    ASSISTANT = "assistant"
    RECRUITER = "recruiter"
    SYSTEM = "system"


ALLOWED_ROLES = {role.value for role in MessageRole}


@dataclass(frozen=True)
class MessageCreate:
    candidate_id: int
    job_id: int
    role: str
    content: str
    message_type: str = "normal"
    llm_provider: str | None = None
    prompt_version: str | None = None
