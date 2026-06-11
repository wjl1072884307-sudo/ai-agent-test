from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from src.config import PROJECT_ROOT, settings
from src.storage.db import connect


class Repository:
    def __init__(
        self,
        database_url: str = settings.database_url,
        base_dir: str | Path = PROJECT_ROOT,
    ) -> None:
        self.database_url = database_url
        self.base_dir = base_dir

    def create_candidate(
        self,
        name: str,
        phone: str | None = None,
        email: str | None = None,
        source: str | None = None,
        status: str = "new",
    ) -> dict[str, Any]:
        candidate_id = self._insert(
            """
            INSERT INTO candidates (name, phone, email, source, status)
            VALUES (?, ?, ?, ?, ?)
            """,
            (name, phone, email, source, status),
        )
        return self.get_candidate(candidate_id)

    def get_candidate(self, candidate_id: int) -> dict[str, Any] | None:
        return self._fetch_one("SELECT * FROM candidates WHERE id = ?", (candidate_id,))

    def list_candidates(self) -> list[dict[str, Any]]:
        return self._fetch_all("SELECT * FROM candidates ORDER BY created_at DESC, id DESC")

    def create_job(
        self,
        title: str,
        company: str | None = None,
        location: str | None = None,
        salary_range: str | None = None,
        job_description: str | None = None,
        requirements: str | None = None,
        status: str = "open",
    ) -> dict[str, Any]:
        job_id = self._insert(
            """
            INSERT INTO jobs (
                title, company, location, salary_range,
                job_description, requirements, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (title, company, location, salary_range, job_description, requirements, status),
        )
        return self.get_job(job_id)

    def get_job(self, job_id: int) -> dict[str, Any] | None:
        return self._fetch_one("SELECT * FROM jobs WHERE id = ?", (job_id,))

    def list_jobs(self) -> list[dict[str, Any]]:
        return self._fetch_all("SELECT * FROM jobs ORDER BY created_at DESC, id DESC")

    def create_job_agent(
        self,
        job_id: int,
        agent_name: str,
        reply_style: str | None = None,
        strategy: str | None = None,
        forbidden_topics: str | None = None,
        follow_up_interval_hours: int = 24,
        is_active: int = 1,
    ) -> dict[str, Any]:
        agent_id = self._insert(
            """
            INSERT INTO job_agents (
                job_id, agent_name, reply_style, strategy, forbidden_topics,
                follow_up_interval_hours, is_active
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job_id,
                agent_name,
                reply_style,
                strategy,
                forbidden_topics,
                follow_up_interval_hours,
                is_active,
            ),
        )
        return self.get_job_agent(agent_id)

    def get_job_agent(self, agent_id: int) -> dict[str, Any] | None:
        return self._fetch_one("SELECT * FROM job_agents WHERE id = ?", (agent_id,))

    def get_active_job_agent(self, job_id: int) -> dict[str, Any] | None:
        return self._fetch_one(
            """
            SELECT *
            FROM job_agents
            WHERE job_id = ? AND is_active = 1
            ORDER BY id DESC
            LIMIT 1
            """,
            (job_id,),
        )

    def update_job_agent(
        self,
        agent_id: int,
        agent_name: str | None = None,
        reply_style: str | None = None,
        strategy: str | None = None,
        forbidden_topics: str | None = None,
        follow_up_interval_hours: int | None = None,
        is_active: int | None = None,
    ) -> dict[str, Any] | None:
        current = self.get_job_agent(agent_id)
        if current is None:
            return None

        with self._connect() as connection:
            connection.execute(
                """
                UPDATE job_agents
                SET agent_name = ?,
                    reply_style = ?,
                    strategy = ?,
                    forbidden_topics = ?,
                    follow_up_interval_hours = ?,
                    is_active = ?,
                    updated_at = datetime('now')
                WHERE id = ?
                """,
                (
                    agent_name if agent_name is not None else current["agent_name"],
                    reply_style if reply_style is not None else current["reply_style"],
                    strategy if strategy is not None else current["strategy"],
                    forbidden_topics if forbidden_topics is not None else current["forbidden_topics"],
                    (
                        follow_up_interval_hours
                        if follow_up_interval_hours is not None
                        else current["follow_up_interval_hours"]
                    ),
                    is_active if is_active is not None else current["is_active"],
                    agent_id,
                ),
            )
        return self.get_job_agent(agent_id)

    def add_conversation(
        self,
        candidate_id: int,
        job_id: int,
        role: str,
        content: str,
        message_type: str = "normal",
        llm_provider: str | None = None,
        prompt_version: str | None = None,
    ) -> dict[str, Any]:
        conversation_id = self._insert(
            """
            INSERT INTO conversations (
                candidate_id, job_id, role, content,
                message_type, llm_provider, prompt_version
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (candidate_id, job_id, role, content, message_type, llm_provider, prompt_version),
        )
        return self.get_conversation(conversation_id)

    def get_conversation(self, conversation_id: int) -> dict[str, Any] | None:
        return self._fetch_one("SELECT * FROM conversations WHERE id = ?", (conversation_id,))

    def list_conversations(
        self,
        candidate_id: int,
        job_id: int,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        return self._fetch_all(
            """
            SELECT *
            FROM conversations
            WHERE candidate_id = ? AND job_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (candidate_id, job_id, limit),
        )

    def upsert_candidate_memory(
        self,
        candidate_id: int,
        job_id: int,
        summary: str | None = None,
        profile_json: str | None = None,
        concerns: str | None = None,
        next_actions: str | None = None,
        last_conversation_id: int | None = None,
    ) -> dict[str, Any]:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO candidate_memory (
                    candidate_id, job_id, summary, profile_json,
                    concerns, next_actions, last_conversation_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(candidate_id, job_id) DO UPDATE SET
                    summary = excluded.summary,
                    profile_json = excluded.profile_json,
                    concerns = excluded.concerns,
                    next_actions = excluded.next_actions,
                    last_conversation_id = excluded.last_conversation_id,
                    updated_at = datetime('now')
                """,
                (
                    candidate_id,
                    job_id,
                    summary,
                    profile_json,
                    concerns,
                    next_actions,
                    last_conversation_id,
                ),
            )
        memory = self.get_candidate_memory(candidate_id, job_id)
        if memory is None:
            raise RuntimeError("Candidate memory was not saved")
        return memory

    def get_candidate_memory(self, candidate_id: int, job_id: int) -> dict[str, Any] | None:
        return self._fetch_one(
            "SELECT * FROM candidate_memory WHERE candidate_id = ? AND job_id = ?",
            (candidate_id, job_id),
        )

    def create_follow_up_task(
        self,
        candidate_id: int,
        job_id: int,
        due_at: str,
        conversation_id: int | None = None,
        status: str = "pending",
        generated_message: str | None = None,
    ) -> dict[str, Any]:
        task_id = self._insert(
            """
            INSERT INTO follow_up_tasks (
                candidate_id, job_id, conversation_id,
                status, due_at, generated_message
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (candidate_id, job_id, conversation_id, status, due_at, generated_message),
        )
        return self.get_follow_up_task(task_id)

    def get_follow_up_task(self, task_id: int) -> dict[str, Any] | None:
        return self._fetch_one("SELECT * FROM follow_up_tasks WHERE id = ?", (task_id,))

    def list_follow_up_tasks(self, status: str | None = None) -> list[dict[str, Any]]:
        if status is None:
            return self._fetch_all("SELECT * FROM follow_up_tasks ORDER BY due_at, id")
        return self._fetch_all(
            "SELECT * FROM follow_up_tasks WHERE status = ? ORDER BY due_at, id",
            (status,),
        )

    def list_due_follow_up_tasks(self, due_at: str) -> list[dict[str, Any]]:
        return self._fetch_all(
            """
            SELECT *
            FROM follow_up_tasks
            WHERE status = 'pending' AND due_at <= ?
            ORDER BY due_at, id
            """,
            (due_at,),
        )

    def update_follow_up_task(
        self,
        task_id: int,
        status: str | None = None,
        last_checked_at: str | None = None,
        generated_message: str | None = None,
    ) -> dict[str, Any] | None:
        current = self.get_follow_up_task(task_id)
        if current is None:
            return None

        with self._connect() as connection:
            connection.execute(
                """
                UPDATE follow_up_tasks
                SET status = ?,
                    last_checked_at = ?,
                    generated_message = ?,
                    updated_at = datetime('now')
                WHERE id = ?
                """,
                (
                    status if status is not None else current["status"],
                    last_checked_at if last_checked_at is not None else current["last_checked_at"],
                    generated_message if generated_message is not None else current["generated_message"],
                    task_id,
                ),
            )
        return self.get_follow_up_task(task_id)

    def has_candidate_message_after(
        self,
        candidate_id: int,
        job_id: int,
        conversation_id: int,
    ) -> bool:
        row = self._fetch_one(
            """
            SELECT id
            FROM conversations
            WHERE candidate_id = ?
              AND job_id = ?
              AND role = 'candidate'
              AND id > ?
            LIMIT 1
            """,
            (candidate_id, job_id, conversation_id),
        )
        return row is not None

    def _connect(self) -> sqlite3.Connection:
        return connect(self.database_url, base_dir=self.base_dir)

    def _insert(self, sql: str, params: tuple[Any, ...]) -> int:
        with self._connect() as connection:
            cursor = connection.execute(sql, params)
            return int(cursor.lastrowid)

    def _fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    def _fetch_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(sql, params).fetchall()
        return [dict(row) for row in rows]
