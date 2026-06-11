from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.job_agent.schemas import JobAgentUpdate  # noqa: E402
from src.job_agent.service import JobAgentService  # noqa: E402
from src.storage.db import init_db  # noqa: E402
from src.storage.repositories import Repository  # noqa: E402
from src.config import settings  # noqa: E402


DEMO_JOB_TITLE = "AI Agent Python 后端工程师"
DEMO_COMPANY = "星河智能科技"
DEMO_CANDIDATE_NAME = "林晓晨"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed demo data for the recruitment agent.")
    parser.add_argument(
        "--database-url",
        default=settings.database_url,
        help="SQLite database URL. Defaults to DATABASE_URL from settings.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    db_path = init_db(args.database_url)
    repo = Repository(args.database_url)
    job_agent_service = JobAgentService(repo)

    job = ensure_demo_job(repo)
    candidate = ensure_demo_candidate(repo)
    agent = job_agent_service.create_default_agent(job["id"])
    agent = job_agent_service.update_agent(
        agent["id"],
        JobAgentUpdate(
            agent_name="Python 后端招聘助手",
            reply_style="专业、友好、简洁，优先给出明确下一步。",
            strategy="先确认候选人的 Python 后端经验、AI Agent 项目经历、到岗时间和薪资预期。",
            forbidden_topics="不要承诺录用结果、最终薪资、面试必过或远程办公特权。",
            follow_up_interval_hours=1,
        ),
    )

    ensure_demo_conversation(repo, candidate["id"], job["id"])
    ensure_demo_memory(repo, candidate["id"], job["id"])
    ensure_demo_follow_up(repo, candidate["id"], job["id"])

    print(f"Seeded demo database: {db_path}")
    print(f"Job: #{job['id']} {job['title']}")
    print(f"Agent: #{agent['id']} {agent['agent_name']}")
    print(f"Candidate: #{candidate['id']} {candidate['name']}")


def ensure_demo_job(repo: Repository) -> dict:
    for job in repo.list_jobs():
        if job["title"] == DEMO_JOB_TITLE and job["company"] == DEMO_COMPANY:
            return job

    return repo.create_job(
        title=DEMO_JOB_TITLE,
        company=DEMO_COMPANY,
        location="上海 / 混合办公",
        salary_range="25k-35k * 14",
        job_description="负责招聘聊天 Agent 后端服务、Prompt 编排、SQLite 存储和 Streamlit Demo 展示。",
        requirements="3 年以上 Python 后端经验，熟悉 FastAPI 或 Streamlit，了解 LLM API 和任务调度。",
    )


def ensure_demo_candidate(repo: Repository) -> dict:
    for candidate in repo.list_candidates():
        if candidate["name"] == DEMO_CANDIDATE_NAME:
            return candidate

    return repo.create_candidate(
        name=DEMO_CANDIDATE_NAME,
        phone="13800000001",
        email="lin.demo@example.com",
        source="GitHub Demo",
        status="chatting",
    )


def ensure_demo_conversation(repo: Repository, candidate_id: int, job_id: int) -> None:
    conversations = repo.list_conversations(candidate_id, job_id, limit=50)
    if conversations:
        return

    repo.add_conversation(
        candidate_id=candidate_id,
        job_id=job_id,
        role="candidate",
        content="你好，我看到这个 Python 后端岗位，想了解一下是否会涉及 AI Agent 项目？",
    )
    repo.add_conversation(
        candidate_id=candidate_id,
        job_id=job_id,
        role="assistant",
        content="会涉及，主要包括招聘聊天 Agent、候选人记忆和自动跟进流程。方便介绍一下您的 Python 后端经验吗？",
        llm_provider="mock",
        prompt_version="job-agent-v1",
    )


def ensure_demo_memory(repo: Repository, candidate_id: int, job_id: int) -> None:
    if repo.get_candidate_memory(candidate_id, job_id):
        return

    last_message = repo.list_conversations(candidate_id, job_id, limit=1)[0]
    repo.upsert_candidate_memory(
        candidate_id=candidate_id,
        job_id=job_id,
        summary="候选人关注岗位是否涉及 AI Agent 项目，已表达初步兴趣。",
        profile_json='{"skills": ["Python"], "interest": "AI Agent", "source": "GitHub Demo"}',
        concerns="希望确认项目内容和技术栈。",
        next_actions="继续了解候选人的后端项目经验和可面试时间。",
        last_conversation_id=last_message["id"],
    )


def ensure_demo_follow_up(repo: Repository, candidate_id: int, job_id: int) -> None:
    pending_tasks = repo.list_follow_up_tasks(status="pending")
    for task in pending_tasks:
        if task["candidate_id"] == candidate_id and task["job_id"] == job_id:
            return

    last_ai_message = next(
        message
        for message in repo.list_conversations(candidate_id, job_id, limit=10)
        if message["role"] == "assistant"
    )
    due_at = (datetime.now() - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
    repo.create_follow_up_task(
        candidate_id=candidate_id,
        job_id=job_id,
        conversation_id=last_ai_message["id"],
        due_at=due_at,
        status="pending",
    )


if __name__ == "__main__":
    main()

