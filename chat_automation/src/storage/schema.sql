PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS candidates (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT,
    email TEXT,
    source TEXT,
    status TEXT NOT NULL DEFAULT 'new',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    company TEXT,
    location TEXT,
    salary_range TEXT,
    job_description TEXT,
    requirements TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS job_agents (
    id INTEGER PRIMARY KEY,
    job_id INTEGER NOT NULL,
    agent_name TEXT NOT NULL,
    reply_style TEXT,
    strategy TEXT,
    forbidden_topics TEXT,
    follow_up_interval_hours INTEGER NOT NULL DEFAULT 24,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (job_id) REFERENCES jobs (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY,
    candidate_id INTEGER NOT NULL,
    job_id INTEGER NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('candidate', 'assistant', 'recruiter', 'system')),
    content TEXT NOT NULL,
    message_type TEXT NOT NULL DEFAULT 'normal',
    llm_provider TEXT,
    prompt_version TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (candidate_id) REFERENCES candidates (id) ON DELETE CASCADE,
    FOREIGN KEY (job_id) REFERENCES jobs (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS candidate_memory (
    id INTEGER PRIMARY KEY,
    candidate_id INTEGER NOT NULL,
    job_id INTEGER NOT NULL,
    summary TEXT,
    profile_json TEXT,
    concerns TEXT,
    next_actions TEXT,
    last_conversation_id INTEGER,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (candidate_id, job_id),
    FOREIGN KEY (candidate_id) REFERENCES candidates (id) ON DELETE CASCADE,
    FOREIGN KEY (job_id) REFERENCES jobs (id) ON DELETE CASCADE,
    FOREIGN KEY (last_conversation_id) REFERENCES conversations (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS follow_up_tasks (
    id INTEGER PRIMARY KEY,
    candidate_id INTEGER NOT NULL,
    job_id INTEGER NOT NULL,
    conversation_id INTEGER,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'done', 'cancelled', 'failed')),
    due_at TEXT NOT NULL,
    last_checked_at TEXT,
    generated_message TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (candidate_id) REFERENCES candidates (id) ON DELETE CASCADE,
    FOREIGN KEY (job_id) REFERENCES jobs (id) ON DELETE CASCADE,
    FOREIGN KEY (conversation_id) REFERENCES conversations (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_conversations_candidate_job_created
    ON conversations (candidate_id, job_id, created_at);

CREATE INDEX IF NOT EXISTS idx_candidate_memory_candidate_job
    ON candidate_memory (candidate_id, job_id);

CREATE INDEX IF NOT EXISTS idx_follow_up_tasks_status_due
    ON follow_up_tasks (status, due_at);

CREATE INDEX IF NOT EXISTS idx_job_agents_job_active
    ON job_agents (job_id, is_active);

