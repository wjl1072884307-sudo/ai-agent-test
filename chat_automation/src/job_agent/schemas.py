from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class JobAgentConfig:
    agent_name: str
    reply_style: str
    strategy: str
    forbidden_topics: str
    follow_up_interval_hours: int = 24
    is_active: int = 1


@dataclass(frozen=True)
class JobAgentUpdate:
    agent_name: str | None = None
    reply_style: str | None = None
    strategy: str | None = None
    forbidden_topics: str | None = None
    follow_up_interval_hours: int | None = None
    is_active: int | None = None

