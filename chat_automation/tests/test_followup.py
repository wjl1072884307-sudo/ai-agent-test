from datetime import datetime, timedelta

import pytest

from src.followup.service import FollowUpService, extract_follow_up_message
from src.job_agent.service import JobAgentService
from src.llm.client import LLMClient
from src.llm.mock import MockProvider
from src.message.service import MessageService
from src.reply.service import ReplyGenerator
from src.storage.db import init_db
from src.storage.repositories import Repository


@pytest.fixture()
def followup_context(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'followup.db').as_posix()}"
    init_db(database_url)
    repo = Repository(database_url)
    job = repo.create_job(title="Python 后端工程师", company="示例科技", location="上海")
    candidate = repo.create_candidate(name="候选人 A")
    repo.create_job_agent(
        job_id=job["id"],
        agent_name="后端招聘助手",
        reply_style="专业、简洁",
        strategy="确认候选人意向",
        forbidden_topics="不要承诺录用",
        follow_up_interval_hours=6,
    )
    message_service = MessageService(repo)
    llm_client = LLMClient(MockProvider())
    reply_generator = ReplyGenerator(
        repository=repo,
        job_agent_service=JobAgentService(repo),
        message_service=message_service,
        llm_client=llm_client,
    )
    service = FollowUpService(
        repository=repo,
        reply_generator=reply_generator,
        message_service=message_service,
    )
    return service, repo, message_service, candidate, job


def test_create_pending_follow_up_task_after_ai_reply(followup_context):
    service, _, message_service, candidate, job = followup_context
    now = datetime(2026, 6, 10, 9, 0, 0)
    ai_message = message_service.save_ai_reply(candidate["id"], job["id"], "方便发一份简历吗？")

    task = service.create_task_for_ai_reply(
        candidate_id=candidate["id"],
        job_id=job["id"],
        conversation_id=ai_message["id"],
        now=now,
    )

    assert task["status"] == "pending"
    assert task["conversation_id"] == ai_message["id"]
    assert task["due_at"] == "2026-06-10 15:00:00"


def test_get_due_tasks(followup_context):
    service, _, message_service, candidate, job = followup_context
    ai_message = message_service.save_ai_reply(candidate["id"], job["id"], "方便继续沟通吗？")
    now = datetime(2026, 6, 10, 9, 0, 0)
    service.create_task_for_ai_reply(candidate["id"], job["id"], ai_message["id"], now=now, interval_hours=1)

    before_due = service.get_due_tasks(now=now + timedelta(minutes=30))
    after_due = service.get_due_tasks(now=now + timedelta(hours=1))

    assert before_due == []
    assert len(after_due) == 1
    assert after_due[0]["status"] == "pending"


def test_process_due_task_cancels_when_candidate_replied(followup_context):
    service, repo, message_service, candidate, job = followup_context
    now = datetime(2026, 6, 10, 9, 0, 0)
    ai_message = message_service.save_ai_reply(candidate["id"], job["id"], "方便发简历吗？")
    task = service.create_task_for_ai_reply(
        candidate_id=candidate["id"],
        job_id=job["id"],
        conversation_id=ai_message["id"],
        now=now,
        interval_hours=1,
    )
    message_service.save_candidate_message(candidate["id"], job["id"], "可以，我稍后发。")

    result = service.process_due_task(task["id"], now=now + timedelta(hours=1))

    assert result.status == "cancelled"
    assert result.assistant_message is None
    assert repo.get_follow_up_task(task["id"])["status"] == "cancelled"


def test_process_due_task_generates_and_saves_follow_up_message(followup_context):
    service, repo, message_service, candidate, job = followup_context
    now = datetime(2026, 6, 10, 9, 0, 0)
    ai_message = message_service.save_ai_reply(candidate["id"], job["id"], "方便发简历吗？")
    task = service.create_task_for_ai_reply(
        candidate_id=candidate["id"],
        job_id=job["id"],
        conversation_id=ai_message["id"],
        now=now,
        interval_hours=1,
    )

    result = service.process_due_task(task["id"], now=now + timedelta(hours=1))
    conversations = repo.list_conversations(candidate["id"], job["id"])
    saved_follow_up = conversations[0]
    saved_task = repo.get_follow_up_task(task["id"])

    assert result.status == "done"
    assert "这个岗位仍在招聘中" in result.generated_message
    assert result.assistant_message["message_type"] == "follow_up"
    assert saved_follow_up["id"] == result.assistant_message["id"]
    assert saved_follow_up["role"] == "assistant"
    assert saved_task["status"] == "done"
    assert saved_task["generated_message"] == result.generated_message


def test_process_due_tasks_handles_all_due_tasks(followup_context):
    service, _, message_service, candidate, job = followup_context
    now = datetime(2026, 6, 10, 9, 0, 0)
    first_ai = message_service.save_ai_reply(candidate["id"], job["id"], "第一条 AI 回复")
    first_task = service.create_task_for_ai_reply(candidate["id"], job["id"], first_ai["id"], now=now, interval_hours=1)
    second_ai = message_service.save_ai_reply(candidate["id"], job["id"], "第二条 AI 回复")
    second_task = service.create_task_for_ai_reply(
        candidate["id"],
        job["id"],
        second_ai["id"],
        now=now,
        interval_hours=3,
    )

    results = service.process_due_tasks(now=now + timedelta(hours=2))

    assert [result.task["id"] for result in results] == [first_task["id"]]
    assert service.repository.get_follow_up_task(first_task["id"])["status"] == "done"
    assert service.repository.get_follow_up_task(second_task["id"])["status"] == "pending"


def test_follow_up_task_requires_assistant_message(followup_context):
    service, _, message_service, candidate, job = followup_context
    candidate_message = message_service.save_candidate_message(candidate["id"], job["id"], "你好")

    with pytest.raises(ValueError, match="assistant message"):
        service.create_task_for_ai_reply(candidate["id"], job["id"], candidate_message["id"])


def test_extract_follow_up_message_supports_json_and_plain_text():
    assert extract_follow_up_message('{"follow_up_message": "方便继续沟通吗？"}') == "方便继续沟通吗？"
    assert extract_follow_up_message("直接跟进") == "直接跟进"

