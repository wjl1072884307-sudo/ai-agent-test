from __future__ import annotations

from src.job_agent.schemas import JobAgentConfig, JobAgentUpdate
from src.storage.repositories import Repository


class JobAgentError(Exception):
    """Base error for job agent operations."""


class JobNotFoundError(JobAgentError):
    """Raised when a job does not exist."""


class JobAgentNotFoundError(JobAgentError):
    """Raised when a job has no active agent."""


class JobAgentService:
    def __init__(self, repository: Repository) -> None:
        self.repository = repository

    def create_default_agent(self, job_id: int) -> dict:
        job = self.repository.get_job(job_id)
        if job is None:
            raise JobNotFoundError(f"Job {job_id} does not exist")

        existing_agent = self.repository.get_active_job_agent(job_id)
        if existing_agent is not None:
            return existing_agent

        config = self.default_config(job["title"])
        return self.repository.create_job_agent(
            job_id=job_id,
            agent_name=config.agent_name,
            reply_style=config.reply_style,
            strategy=config.strategy,
            forbidden_topics=config.forbidden_topics,
            follow_up_interval_hours=config.follow_up_interval_hours,
            is_active=config.is_active,
        )

    def get_active_agent(self, job_id: int, create_if_missing: bool = False) -> dict:
        job = self.repository.get_job(job_id)
        if job is None:
            raise JobNotFoundError(f"Job {job_id} does not exist")

        agent = self.repository.get_active_job_agent(job_id)
        if agent is not None:
            return agent

        if create_if_missing:
            return self.create_default_agent(job_id)

        raise JobAgentNotFoundError(f"Job {job_id} has no active agent")

    def update_agent(self, agent_id: int, update: JobAgentUpdate) -> dict:
        if update.follow_up_interval_hours is not None and update.follow_up_interval_hours <= 0:
            raise ValueError("follow_up_interval_hours must be greater than 0")

        agent = self.repository.update_job_agent(
            agent_id=agent_id,
            agent_name=update.agent_name,
            reply_style=update.reply_style,
            strategy=update.strategy,
            forbidden_topics=update.forbidden_topics,
            follow_up_interval_hours=update.follow_up_interval_hours,
            is_active=update.is_active,
        )
        if agent is None:
            raise JobAgentNotFoundError(f"Job agent {agent_id} does not exist")
        return agent

    @staticmethod
    def default_config(job_title: str) -> JobAgentConfig:
        return JobAgentConfig(
            agent_name=f"{job_title}招聘助手",
            reply_style="专业、礼貌、简洁，避免过度承诺。",
            strategy="优先确认候选人的背景、意向、可面试时间和关键关注点。",
            forbidden_topics="不得承诺录用结果、最终薪资、面试必过或任何未确认福利。",
            follow_up_interval_hours=24,
        )

