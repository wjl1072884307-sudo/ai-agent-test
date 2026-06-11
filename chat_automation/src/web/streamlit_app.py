from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.app import RecruitmentAutoReplyApp  # noqa: E402
from src.config import settings  # noqa: E402
from src.followup.service import FollowUpService  # noqa: E402
from src.job_agent.schemas import JobAgentUpdate  # noqa: E402
from src.llm.client import LLMClient  # noqa: E402
from src.storage.db import init_db  # noqa: E402
from src.storage.repositories import Repository  # noqa: E402


st.set_page_config(
    page_title="AI 招聘自动回复 Agent",
    page_icon=None,
    layout="wide",
)


@st.cache_resource
def get_services() -> tuple[Repository, RecruitmentAutoReplyApp, FollowUpService]:
    init_db(settings.database_url)
    repository = Repository(settings.database_url)
    llm_client = LLMClient.from_settings(settings)
    app = RecruitmentAutoReplyApp.create(repository, llm_client)
    followup_service = FollowUpService(
        repository=repository,
        reply_generator=app.reply_generator,
        message_service=app.message_service,
    )
    return repository, app, followup_service


repo, auto_reply_app, followup_service = get_services()


def main() -> None:
    st.title("AI 招聘自动回复 Agent")
    st.caption(f"当前模型 Provider：{auto_reply_app.llm_client.provider.provider_name}")

    tabs = st.tabs(["职位与 Agent", "候选人", "聊天", "跟进任务"])

    with tabs[0]:
        render_jobs_and_agents()

    with tabs[1]:
        render_candidates()

    with tabs[2]:
        render_chat()

    with tabs[3]:
        render_followups()


def render_jobs_and_agents() -> None:
    left, right = st.columns([1, 1])

    with left:
        st.subheader("创建职位")
        with st.form("create_job_form", clear_on_submit=True):
            title = st.text_input("职位名称", placeholder="Python 后端工程师")
            company = st.text_input("公司名称", placeholder="示例科技")
            location = st.text_input("工作地点", placeholder="上海")
            salary_range = st.text_input("薪资范围", placeholder="25k-35k")
            job_description = st.text_area("岗位职责", placeholder="负责 AI Agent 后端服务开发")
            requirements = st.text_area("任职要求", placeholder="熟悉 Python、SQLite 和 LLM API")
            submitted = st.form_submit_button("创建职位")

        if submitted:
            if not title.strip():
                st.error("职位名称不能为空")
            else:
                job = repo.create_job(
                    title=title.strip(),
                    company=empty_to_none(company),
                    location=empty_to_none(location),
                    salary_range=empty_to_none(salary_range),
                    job_description=empty_to_none(job_description),
                    requirements=empty_to_none(requirements),
                )
                auto_reply_app.job_agent_service.create_default_agent(job["id"])
                st.success(f"已创建职位：{job['title']}")
                st.rerun()

    with right:
        st.subheader("Agent 配置")
        jobs = repo.list_jobs()
        if not jobs:
            st.info("请先创建一个职位。")
            return

        selected_job = select_record("选择职位", jobs, "title", "agent_job_select")
        agent = auto_reply_app.job_agent_service.get_active_agent(selected_job["id"], create_if_missing=True)

        with st.form("update_agent_form"):
            agent_name = st.text_input("Agent 名称", value=agent["agent_name"])
            reply_style = st.text_area("回复风格", value=agent["reply_style"] or "", height=80)
            strategy = st.text_area("话术策略", value=agent["strategy"] or "", height=100)
            forbidden_topics = st.text_area("禁忌话术", value=agent["forbidden_topics"] or "", height=100)
            follow_up_interval = st.number_input(
                "跟进间隔（小时）",
                min_value=1,
                max_value=168,
                value=int(agent["follow_up_interval_hours"] or 24),
            )
            submitted = st.form_submit_button("保存 Agent 配置")

        if submitted:
            updated = auto_reply_app.job_agent_service.update_agent(
                agent["id"],
                JobAgentUpdate(
                    agent_name=agent_name.strip() or agent["agent_name"],
                    reply_style=reply_style.strip(),
                    strategy=strategy.strip(),
                    forbidden_topics=forbidden_topics.strip(),
                    follow_up_interval_hours=int(follow_up_interval),
                ),
            )
            st.success(f"已更新 Agent：{updated['agent_name']}")
            st.rerun()


def render_candidates() -> None:
    left, right = st.columns([1, 1])

    with left:
        st.subheader("创建候选人")
        with st.form("create_candidate_form", clear_on_submit=True):
            name = st.text_input("候选人姓名", placeholder="张三")
            phone = st.text_input("手机号")
            email = st.text_input("邮箱")
            source = st.text_input("来源", placeholder="模拟输入")
            submitted = st.form_submit_button("创建候选人")

        if submitted:
            if not name.strip():
                st.error("候选人姓名不能为空")
            else:
                candidate = repo.create_candidate(
                    name=name.strip(),
                    phone=empty_to_none(phone),
                    email=empty_to_none(email),
                    source=empty_to_none(source),
                )
                st.success(f"已创建候选人：{candidate['name']}")
                st.rerun()

    with right:
        st.subheader("候选人列表")
        candidates = repo.list_candidates()
        if not candidates:
            st.info("暂无候选人。")
            return
        st.dataframe(
            [
                {
                    "ID": item["id"],
                    "姓名": item["name"],
                    "状态": item["status"],
                    "来源": item["source"] or "",
                    "创建时间": item["created_at"],
                }
                for item in candidates
            ],
            use_container_width=True,
            hide_index=True,
        )


def render_chat() -> None:
    jobs = repo.list_jobs()
    candidates = repo.list_candidates()
    if not jobs or not candidates:
        st.info("请先创建职位和候选人。")
        return

    selected_job = select_record("职位", jobs, "title", "chat_job_select")
    selected_candidate = select_record("候选人", candidates, "name", "chat_candidate_select")

    left, right = st.columns([2, 1])

    with left:
        st.subheader("聊天模拟")
        messages = auto_reply_app.message_service.get_recent_messages(
            candidate_id=selected_candidate["id"],
            job_id=selected_job["id"],
            limit=50,
        )
        if messages:
            for message in messages:
                role = "assistant" if message["role"] == "assistant" else "user"
                with st.chat_message(role):
                    st.write(message["content"])
                    st.caption(f"{message['role']} · {message['message_type']} · {message['created_at']}")
        else:
            st.info("暂无聊天记录。")

        with st.form("chat_form", clear_on_submit=True):
            content = st.text_area("候选人新消息", placeholder="你好，这个岗位还在招聘吗？", height=100)
            create_followup = st.checkbox("AI 回复后创建跟进任务", value=True)
            submitted = st.form_submit_button("发送并生成 AI 回复")

        if submitted:
            if not content.strip():
                st.error("消息内容不能为空")
            else:
                with st.spinner("正在生成 AI 回复..."):
                    result = auto_reply_app.handle_candidate_message(
                        candidate_id=selected_candidate["id"],
                        job_id=selected_job["id"],
                        message=content.strip(),
                    )
                    if create_followup:
                        followup_service.create_task_for_ai_reply(
                            candidate_id=selected_candidate["id"],
                            job_id=selected_job["id"],
                            conversation_id=result.assistant_message["id"],
                        )
                st.success("AI 回复已生成并保存。")
                st.rerun()

    with right:
        st.subheader("候选人记忆")
        memory = repo.get_candidate_memory(selected_candidate["id"], selected_job["id"])
        if memory:
            st.text_area("摘要", value=memory["summary"] or "", height=120, disabled=True)
            st.text_area("关注点", value=memory["concerns"] or "", height=90, disabled=True)
            st.text_area("下一步", value=memory["next_actions"] or "", height=90, disabled=True)
            with st.expander("结构化画像 JSON"):
                st.code(memory["profile_json"] or "{}", language="json")
        else:
            st.info("暂无候选人记忆。")


def render_followups() -> None:
    pending_tasks = repo.list_follow_up_tasks(status="pending")
    due_tasks = followup_service.get_due_tasks(datetime.now())

    top_left, top_right = st.columns([1, 1])
    top_left.metric("Pending", len(pending_tasks))
    top_right.metric("Due Now", len(due_tasks))

    if st.button("处理所有到期任务"):
        results = followup_service.process_due_tasks(datetime.now())
        st.success(f"已处理 {len(results)} 个到期任务。")
        st.rerun()

    if not pending_tasks:
        st.info("暂无 pending 跟进任务。")
        return

    for task in pending_tasks:
        candidate = repo.get_candidate(task["candidate_id"])
        job = repo.get_job(task["job_id"])
        with st.expander(
            f"任务 #{task['id']} · {candidate['name'] if candidate else '未知候选人'} · "
            f"{job['title'] if job else '未知职位'} · due {task['due_at']}",
            expanded=task in due_tasks,
        ):
            st.write(f"状态：{task['status']}")
            st.write(f"触发消息 ID：{task['conversation_id']}")
            col1, col2 = st.columns([1, 1])
            if col1.button("手动触发", key=f"process_task_{task['id']}"):
                result = followup_service.process_due_task(task["id"], datetime.now())
                if result.status == "done":
                    st.success(result.generated_message)
                elif result.status == "cancelled":
                    st.info("候选人已有新回复，任务已取消。")
                else:
                    st.warning(f"任务状态：{result.status}")
                st.rerun()
            if col2.button("取消任务", key=f"cancel_task_{task['id']}"):
                followup_service.cancel_task(task["id"], datetime.now())
                st.success("任务已取消。")
                st.rerun()


def select_record(label: str, records: list[dict[str, Any]], display_key: str, key: str) -> dict[str, Any]:
    options = {f"{record[display_key]} · #{record['id']}": record for record in records}
    selected_label = st.selectbox(label, list(options.keys()), key=key)
    return options[selected_label]


def empty_to_none(value: str) -> str | None:
    value = value.strip()
    return value or None


if __name__ == "__main__":
    main()

