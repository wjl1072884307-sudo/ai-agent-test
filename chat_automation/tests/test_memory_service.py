import json

import pytest

from src.llm.client import LLMClient
from src.llm.mock import MockProvider
from src.memory.prompts import build_memory_update_prompt
from src.memory.service import CandidateMemoryService
from src.storage.db import init_db
from src.storage.repositories import Repository


@pytest.fixture()
def memory_context(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'memory.db').as_posix()}"
    init_db(database_url)
    repo = Repository(database_url)
    candidate = repo.create_candidate(name="候选人 A")
    job = repo.create_job(title="Python 后端工程师")
    service = CandidateMemoryService(repo, LLMClient(MockProvider()))
    return service, repo, candidate, job


def test_new_candidate_has_empty_memory_context(memory_context):
    service, _, candidate, job = memory_context

    assert service.get_memory(candidate["id"], job["id"]) is None
    assert service.get_memory_context(candidate["id"], job["id"]) == ""


def test_update_memory_creates_summary_and_profile(memory_context):
    service, _, candidate, job = memory_context

    memory = service.update_memory(
        candidate_id=candidate["id"],
        job_id=job["id"],
        summary_delta="候选人有三年 Python 后端经验",
        profile_updates={"skills": ["Python", "FastAPI"], "expected_salary": "30k"},
        concerns="关注薪资和通勤",
        next_actions="确认可面试时间",
    )

    profile = json.loads(memory["profile_json"])
    assert memory["summary"] == "候选人有三年 Python 后端经验"
    assert profile["skills"] == ["Python", "FastAPI"]
    assert profile["expected_salary"] == "30k"
    assert memory["concerns"] == "关注薪资和通勤"
    assert memory["next_actions"] == "确认可面试时间"


def test_update_memory_merges_with_existing_memory(memory_context):
    service, _, candidate, job = memory_context
    service.update_memory(
        candidate_id=candidate["id"],
        job_id=job["id"],
        summary_delta="候选人有三年 Python 后端经验",
        profile_updates={"skills": ["Python"]},
        concerns="关注薪资",
    )

    updated = service.update_memory(
        candidate_id=candidate["id"],
        job_id=job["id"],
        summary_delta="候选人可以本周面试",
        profile_updates={"availability": "本周"},
        next_actions="发送面试时间选项",
    )

    profile = json.loads(updated["profile_json"])
    assert "候选人有三年 Python 后端经验" in updated["summary"]
    assert "候选人可以本周面试" in updated["summary"]
    assert profile["skills"] == ["Python"]
    assert profile["availability"] == "本周"
    assert updated["concerns"] == "关注薪资"
    assert updated["next_actions"] == "发送面试时间选项"


def test_update_from_llm_response_uses_memory_updates(memory_context):
    service, repo, candidate, job = memory_context
    conversation = repo.add_conversation(
        candidate_id=candidate["id"],
        job_id=job["id"],
        role="assistant",
        content="方便介绍一下项目经验吗？",
    )
    llm_response = json.dumps(
        {
            "reply": "好的",
            "intent": "job_detail",
            "memory_updates": {
                "summary_delta": "候选人询问岗位细节",
                "profile_updates": {"last_topic": "job_detail"},
                "concerns": "岗位职责",
                "next_actions": "说明岗位职责",
            },
        },
        ensure_ascii=False,
    )

    memory = service.update_from_llm_response(
        candidate_id=candidate["id"],
        job_id=job["id"],
        llm_response=llm_response,
        last_conversation_id=conversation["id"],
    )

    assert memory["summary"] == "候选人询问岗位细节"
    assert json.loads(memory["profile_json"])["last_topic"] == "job_detail"
    assert memory["last_conversation_id"] == conversation["id"]


def test_generate_summary_with_mock_llm_is_stable(memory_context):
    service, repo, candidate, job = memory_context
    repo.add_conversation(candidate["id"], job["id"], "candidate", "你好，我想了解岗位。")
    conversations = repo.list_conversations(candidate["id"], job["id"])

    memory = service.generate_summary(candidate["id"], job["id"], conversations)

    assert "候选人发送了新消息" in memory["summary"]
    assert json.loads(memory["profile_json"])["last_intent"] == "unknown"
    assert memory["next_actions"] == "继续了解候选人的背景、意向和可面试时间。"


def test_memory_update_prompt_contains_existing_memory_and_history(memory_context):
    service, repo, candidate, job = memory_context
    service.update_memory(
        candidate_id=candidate["id"],
        job_id=job["id"],
        summary_delta="候选人关注远程办公",
    )
    repo.add_conversation(candidate["id"], job["id"], "candidate", "可以远程吗？")

    prompt = build_memory_update_prompt(
        existing_memory=service.get_memory(candidate["id"], job["id"]),
        recent_conversations=repo.list_conversations(candidate["id"], job["id"]),
    )

    assert "候选人关注远程办公" in prompt
    assert "candidate: 可以远程吗？" in prompt
    assert '"summary": "候选人当前情况摘要"' in prompt

