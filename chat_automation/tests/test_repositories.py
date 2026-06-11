import pytest

from src.storage.db import init_db
from src.storage.repositories import Repository


@pytest.fixture()
def repo(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'repo.db').as_posix()}"
    init_db(database_url)
    return Repository(database_url)


def test_create_and_get_candidate(repo):
    candidate = repo.create_candidate(
        name="张三",
        phone="13800000000",
        email="zhangsan@example.com",
        source="demo",
    )

    saved = repo.get_candidate(candidate["id"])

    assert saved["name"] == "张三"
    assert saved["status"] == "new"
    assert saved["source"] == "demo"


def test_create_and_get_job(repo):
    job = repo.create_job(
        title="Python 后端工程师",
        company="示例科技",
        location="上海",
        salary_range="25k-35k",
        job_description="负责 AI Agent 后端服务",
        requirements="熟悉 Python 和 FastAPI",
    )

    saved = repo.get_job(job["id"])

    assert saved["title"] == "Python 后端工程师"
    assert saved["company"] == "示例科技"
    assert saved["status"] == "open"


def test_create_and_get_job_agent(repo):
    job = repo.create_job(title="AI 工程师")

    agent = repo.create_job_agent(
        job_id=job["id"],
        agent_name="AI 工程师招聘助手",
        reply_style="专业、简洁",
        strategy="优先确认候选人项目经验",
        forbidden_topics="不要承诺录用",
        follow_up_interval_hours=12,
    )
    active_agent = repo.get_active_job_agent(job["id"])

    assert agent["agent_name"] == "AI 工程师招聘助手"
    assert active_agent["id"] == agent["id"]
    assert active_agent["follow_up_interval_hours"] == 12


def test_add_and_list_conversations(repo):
    candidate = repo.create_candidate(name="李四")
    job = repo.create_job(title="数据工程师")

    first = repo.add_conversation(
        candidate_id=candidate["id"],
        job_id=job["id"],
        role="candidate",
        content="这个岗位还在招吗？",
    )
    second = repo.add_conversation(
        candidate_id=candidate["id"],
        job_id=job["id"],
        role="assistant",
        content="还在招聘，可以了解一下您的背景吗？",
        llm_provider="mock",
        prompt_version="v1",
    )

    conversations = repo.list_conversations(candidate["id"], job["id"])

    assert repo.get_conversation(first["id"])["content"] == "这个岗位还在招吗？"
    assert conversations[0]["id"] == second["id"]
    assert conversations[1]["id"] == first["id"]


def test_upsert_and_get_candidate_memory(repo):
    candidate = repo.create_candidate(name="王五")
    job = repo.create_job(title="产品经理")
    conversation = repo.add_conversation(
        candidate_id=candidate["id"],
        job_id=job["id"],
        role="candidate",
        content="我比较关心远程办公。",
    )

    memory = repo.upsert_candidate_memory(
        candidate_id=candidate["id"],
        job_id=job["id"],
        summary="候选人关注远程办公",
        profile_json='{"focus": "remote"}',
        concerns="远程办公",
        next_actions="确认岗位远程政策",
        last_conversation_id=conversation["id"],
    )
    updated = repo.upsert_candidate_memory(
        candidate_id=candidate["id"],
        job_id=job["id"],
        summary="候选人关注远程办公和面试时间",
        profile_json='{"focus": "remote, interview"}',
        concerns="远程办公、面试时间",
        next_actions="提供可选面试时间",
        last_conversation_id=conversation["id"],
    )

    assert memory["id"] == updated["id"]
    assert repo.get_candidate_memory(candidate["id"], job["id"])["summary"] == "候选人关注远程办公和面试时间"


def test_create_and_list_follow_up_tasks(repo):
    candidate = repo.create_candidate(name="赵六")
    job = repo.create_job(title="前端工程师")
    conversation = repo.add_conversation(
        candidate_id=candidate["id"],
        job_id=job["id"],
        role="assistant",
        content="方便发一份简历吗？",
    )

    task = repo.create_follow_up_task(
        candidate_id=candidate["id"],
        job_id=job["id"],
        conversation_id=conversation["id"],
        due_at="2026-06-11 10:00:00",
    )
    pending_tasks = repo.list_follow_up_tasks(status="pending")

    assert repo.get_follow_up_task(task["id"])["status"] == "pending"
    assert pending_tasks[0]["id"] == task["id"]

