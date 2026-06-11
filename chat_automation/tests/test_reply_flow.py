import json

import pytest

from src.app import RecruitmentAutoReplyApp, extract_reply_text
from src.llm.client import LLMClient
from src.llm.mock import MockProvider
from src.storage.db import init_db
from src.storage.repositories import Repository


@pytest.fixture()
def reply_flow_context(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'reply_flow.db').as_posix()}"
    init_db(database_url)
    repo = Repository(database_url)
    job = repo.create_job(
        title="Python 后端工程师",
        company="示例科技",
        location="上海",
        salary_range="25k-35k",
        job_description="负责 AI Agent 后端服务开发",
        requirements="熟悉 Python 和 SQLite",
    )
    candidate = repo.create_candidate(name="候选人 A")
    repo.create_job_agent(
        job_id=job["id"],
        agent_name="后端招聘助手",
        reply_style="专业、简洁",
        strategy="优先确认 Python 项目经验",
        forbidden_topics="不要承诺录用",
    )
    app = RecruitmentAutoReplyApp.create(repo, LLMClient(MockProvider()))
    return app, repo, candidate, job


def test_handle_candidate_message_returns_ai_reply(reply_flow_context):
    app, _, candidate, job = reply_flow_context

    result = app.handle_candidate_message(
        candidate_id=candidate["id"],
        job_id=job["id"],
        message="你好，这个岗位还在招聘吗？",
    )

    assert result.reply == "您好，这个岗位仍在招聘中。方便简单介绍一下您的相关经验和当前求职意向吗？"
    assert result.candidate_message["role"] == "candidate"
    assert result.assistant_message["role"] == "assistant"


def test_reply_flow_saves_candidate_and_assistant_messages(reply_flow_context):
    app, repo, candidate, job = reply_flow_context

    result = app.handle_candidate_message(candidate["id"], job["id"], "我有三年 Python 经验")
    conversations = list(reversed(repo.list_conversations(candidate["id"], job["id"])))

    assert len(conversations) == 2
    assert conversations[0]["id"] == result.candidate_message["id"]
    assert conversations[0]["content"] == "我有三年 Python 经验"
    assert conversations[1]["id"] == result.assistant_message["id"]
    assert conversations[1]["content"] == result.reply
    assert conversations[1]["llm_provider"] == "mock"


def test_reply_flow_creates_or_updates_candidate_memory(reply_flow_context):
    app, repo, candidate, job = reply_flow_context

    first = app.handle_candidate_message(candidate["id"], job["id"], "我想了解岗位职责")
    second = app.handle_candidate_message(candidate["id"], job["id"], "我下周可以面试")

    memory = repo.get_candidate_memory(candidate["id"], job["id"])
    profile = json.loads(memory["profile_json"])

    assert first.candidate_memory["id"] == second.candidate_memory["id"]
    assert "候选人发送了新消息" in memory["summary"]
    assert profile["last_intent"] == "unknown"
    assert memory["last_conversation_id"] == second.assistant_message["id"]


def test_reply_flow_can_create_default_agent_when_missing(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'default_agent.db').as_posix()}"
    init_db(database_url)
    repo = Repository(database_url)
    job = repo.create_job(title="数据工程师")
    candidate = repo.create_candidate(name="候选人 B")
    app = RecruitmentAutoReplyApp.create(repo, LLMClient(MockProvider()))

    result = app.handle_candidate_message(candidate["id"], job["id"], "你好")

    assert result.reply
    assert repo.get_active_job_agent(job["id"])["agent_name"] == "数据工程师招聘助手"


def test_reply_flow_raises_for_missing_candidate(reply_flow_context):
    app, _, _, job = reply_flow_context

    with pytest.raises(ValueError, match="Candidate 999 does not exist"):
        app.handle_candidate_message(999, job["id"], "你好")


def test_extract_reply_text_falls_back_for_plain_text():
    assert extract_reply_text("直接回复") == "直接回复"


def test_extract_reply_text_supports_follow_up_message():
    response = json.dumps({"follow_up_message": "方便继续沟通吗？"}, ensure_ascii=False)

    assert extract_reply_text(response) == "方便继续沟通吗？"

