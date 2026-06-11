import pytest

from src.job_agent.schemas import JobAgentUpdate
from src.job_agent.service import JobAgentNotFoundError, JobAgentService, JobNotFoundError
from src.storage.db import init_db
from src.storage.repositories import Repository


@pytest.fixture()
def service(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'job_agent.db').as_posix()}"
    init_db(database_url)
    repo = Repository(database_url)
    return JobAgentService(repo), repo


def test_create_default_agent_for_job(service):
    job_agent_service, repo = service
    job = repo.create_job(title="Python 后端工程师")

    agent = job_agent_service.create_default_agent(job["id"])

    assert agent["job_id"] == job["id"]
    assert agent["agent_name"] == "Python 后端工程师招聘助手"
    assert agent["follow_up_interval_hours"] == 24
    assert "不得承诺录用结果" in agent["forbidden_topics"]


def test_create_default_agent_reuses_existing_active_agent(service):
    job_agent_service, repo = service
    job = repo.create_job(title="AI 工程师")
    first_agent = job_agent_service.create_default_agent(job["id"])

    second_agent = job_agent_service.create_default_agent(job["id"])

    assert second_agent["id"] == first_agent["id"]


def test_update_agent_configuration(service):
    job_agent_service, repo = service
    job = repo.create_job(title="数据工程师")
    agent = job_agent_service.create_default_agent(job["id"])

    updated = job_agent_service.update_agent(
        agent["id"],
        JobAgentUpdate(
            reply_style="温和、直接",
            strategy="先确认数据仓库经验",
            forbidden_topics="不要承诺远程办公",
            follow_up_interval_hours=8,
        ),
    )

    assert updated["reply_style"] == "温和、直接"
    assert updated["strategy"] == "先确认数据仓库经验"
    assert updated["forbidden_topics"] == "不要承诺远程办公"
    assert updated["follow_up_interval_hours"] == 8


def test_get_active_agent(service):
    job_agent_service, repo = service
    job = repo.create_job(title="产品经理")
    created = job_agent_service.create_default_agent(job["id"])

    active = job_agent_service.get_active_agent(job["id"])

    assert active["id"] == created["id"]


def test_get_active_agent_can_create_default_when_missing(service):
    job_agent_service, repo = service
    job = repo.create_job(title="前端工程师")

    agent = job_agent_service.get_active_agent(job["id"], create_if_missing=True)

    assert agent["agent_name"] == "前端工程师招聘助手"


def test_get_active_agent_raises_clear_error_when_missing(service):
    job_agent_service, repo = service
    job = repo.create_job(title="测试工程师")

    with pytest.raises(JobAgentNotFoundError, match="has no active agent"):
        job_agent_service.get_active_agent(job["id"])


def test_missing_job_raises_clear_error(service):
    job_agent_service, _ = service

    with pytest.raises(JobNotFoundError, match="does not exist"):
        job_agent_service.create_default_agent(999)

