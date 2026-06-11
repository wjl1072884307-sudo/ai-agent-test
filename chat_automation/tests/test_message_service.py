import pytest

from src.message.schemas import MessageCreate, MessageRole
from src.message.service import MessageService, MessageValidationError
from src.storage.db import init_db
from src.storage.repositories import Repository


@pytest.fixture()
def message_context(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'messages.db').as_posix()}"
    init_db(database_url)
    repo = Repository(database_url)
    candidate = repo.create_candidate(name="候选人 A")
    job = repo.create_job(title="Python 工程师")
    return MessageService(repo), candidate, job


def test_save_candidate_message(message_context):
    service, candidate, job = message_context

    message = service.save_candidate_message(
        candidate_id=candidate["id"],
        job_id=job["id"],
        content="这个岗位还在招聘吗？",
    )

    assert message["role"] == MessageRole.CANDIDATE.value
    assert message["content"] == "这个岗位还在招聘吗？"
    assert message["message_type"] == "normal"


def test_save_ai_reply(message_context):
    service, candidate, job = message_context

    message = service.save_ai_reply(
        candidate_id=candidate["id"],
        job_id=job["id"],
        content="还在招聘，可以简单介绍一下您的项目经验吗？",
        llm_provider="mock",
        prompt_version="job-agent-v1",
    )

    assert message["role"] == MessageRole.ASSISTANT.value
    assert message["llm_provider"] == "mock"
    assert message["prompt_version"] == "job-agent-v1"


def test_get_recent_messages_by_candidate_and_job(message_context):
    service, candidate, job = message_context

    first = service.save_candidate_message(candidate["id"], job["id"], "你好")
    second = service.save_ai_reply(candidate["id"], job["id"], "你好，可以了解下您的背景吗？")
    third = service.save_candidate_message(candidate["id"], job["id"], "我做过三年 Python")

    messages = service.get_recent_messages(candidate["id"], job["id"], limit=2)

    assert [message["id"] for message in messages] == [second["id"], third["id"]]
    assert first["id"] not in {message["id"] for message in messages}


def test_get_recent_messages_can_return_newest_first(message_context):
    service, candidate, job = message_context
    first = service.save_candidate_message(candidate["id"], job["id"], "第一条")
    second = service.save_ai_reply(candidate["id"], job["id"], "第二条")

    messages = service.get_recent_messages(
        candidate["id"],
        job["id"],
        limit=2,
        chronological=False,
    )

    assert [message["id"] for message in messages] == [second["id"], first["id"]]


def test_role_must_be_allowed(message_context):
    service, candidate, job = message_context

    with pytest.raises(MessageValidationError, match="Invalid message role"):
        service.save_message(
            MessageCreate(
                candidate_id=candidate["id"],
                job_id=job["id"],
                role="visitor",
                content="非法角色",
            )
        )


def test_content_cannot_be_empty(message_context):
    service, candidate, job = message_context

    with pytest.raises(MessageValidationError, match="cannot be empty"):
        service.save_candidate_message(candidate["id"], job["id"], "   ")


def test_limit_must_be_positive(message_context):
    service, candidate, job = message_context

    with pytest.raises(MessageValidationError, match="limit"):
        service.get_recent_messages(candidate["id"], job["id"], limit=0)

