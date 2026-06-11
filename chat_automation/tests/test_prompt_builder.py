import pytest

from src.job_agent.service import JobAgentService
from src.llm.client import LLMClient
from src.llm.mock import MockProvider
from src.message.service import MessageService
from src.reply.prompts import build_follow_up_prompt, build_reply_prompt, build_summary_prompt
from src.reply.service import ReplyGenerator
from src.storage.db import init_db
from src.storage.repositories import Repository


@pytest.fixture()
def prompt_context(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'prompt.db').as_posix()}"
    init_db(database_url)
    repo = Repository(database_url)
    job = repo.create_job(
        title="Python 后端工程师",
        company="示例科技",
        location="上海",
        salary_range="25k-35k",
        job_description="负责 AI Agent 后端服务开发",
        requirements="熟悉 Python、SQLite 和 LLM API",
    )
    candidate = repo.create_candidate(name="候选人 A")
    agent = repo.create_job_agent(
        job_id=job["id"],
        agent_name="后端招聘助手",
        reply_style="专业、简洁",
        strategy="优先确认 Python 项目经验和到岗时间",
        forbidden_topics="不要承诺录用或最终薪资",
        follow_up_interval_hours=12,
    )
    repo.upsert_candidate_memory(
        candidate_id=candidate["id"],
        job_id=job["id"],
        summary="候选人有三年 Python 经验",
        concerns="关注薪资和通勤",
        next_actions="确认可面试时间",
    )
    message_service = MessageService(repo)
    message_service.save_candidate_message(candidate["id"], job["id"], "这个岗位支持远程吗？")
    message_service.save_ai_reply(candidate["id"], job["id"], "目前以混合办公为主。")
    generator = ReplyGenerator(
        repository=repo,
        job_agent_service=JobAgentService(repo),
        message_service=message_service,
        llm_client=LLMClient(MockProvider()),
    )
    return repo, job, candidate, agent, generator


def test_build_reply_prompt_injects_job_agent_memory_history_and_current_message(prompt_context):
    repo, job, candidate, agent, _ = prompt_context
    recent = repo.list_conversations(candidate["id"], job["id"])

    prompt = build_reply_prompt(
        job=job,
        agent=agent,
        candidate_memory="候选人有三年 Python 经验",
        recent_conversations=list(reversed(recent)),
        current_message="薪资范围是多少？",
    )

    assert "职位名称：Python 后端工程师" in prompt
    assert "公司名称：示例科技" in prompt
    assert "专业、简洁" in prompt
    assert "优先确认 Python 项目经验和到岗时间" in prompt
    assert "不要承诺录用或最终薪资" in prompt
    assert "候选人有三年 Python 经验" in prompt
    assert "candidate: 这个岗位支持远程吗？" in prompt
    assert "assistant: 目前以混合办公为主。" in prompt
    assert "薪资范围是多少？" in prompt


def test_build_follow_up_prompt_injects_last_conversation_and_memory(prompt_context):
    repo, job, candidate, agent, _ = prompt_context
    last_conversation = repo.list_conversations(candidate["id"], job["id"], limit=1)[0]

    prompt = build_follow_up_prompt(
        job=job,
        agent=agent,
        candidate_memory="候选人关注薪资和通勤",
        last_conversation=last_conversation,
    )

    assert "Python 后端工程师 / 示例科技 / 上海" in prompt
    assert "候选人关注薪资和通勤" in prompt
    assert "上一轮聊天" in prompt
    assert "assistant: 目前以混合办公为主。" in prompt
    assert "不要催促或施压" in prompt


def test_build_summary_prompt_injects_conversation_history(prompt_context):
    repo, job, candidate, _, _ = prompt_context
    conversations = list(reversed(repo.list_conversations(candidate["id"], job["id"])))

    prompt = build_summary_prompt(
        job=job,
        candidate_memory="候选人有三年 Python 经验",
        conversation_history=conversations,
    )

    assert "职位名称：Python 后端工程师" in prompt
    assert "候选人有三年 Python 经验" in prompt
    assert "candidate: 这个岗位支持远程吗？" in prompt
    assert "assistant: 目前以混合办公为主。" in prompt
    assert '"match_points": ["匹配点"]' in prompt


def test_reply_generator_builds_prompt_from_services(prompt_context):
    _, job, candidate, _, generator = prompt_context

    prompt = generator.build_job_reply_prompt(
        candidate_id=candidate["id"],
        job_id=job["id"],
        current_message="我什么时候可以面试？",
    )

    assert "候选人有三年 Python 经验" in prompt
    assert "关注薪资和通勤" in prompt
    assert "确认可面试时间" in prompt
    assert "我什么时候可以面试？" in prompt


def test_reply_generator_can_call_mock_llm(prompt_context):
    _, job, candidate, _, generator = prompt_context

    response = generator.generate_reply(
        candidate_id=candidate["id"],
        job_id=job["id"],
        current_message="你好",
    )

    assert "这个岗位仍在招聘中" in response

