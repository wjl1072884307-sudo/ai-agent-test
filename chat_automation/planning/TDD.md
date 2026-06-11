# AI 招聘自动回复 Agent TDD

> TDD 在本文中表示 Technical Design Document，即技术设计文档。

## 1. 系统架构设计

系统采用轻量级分层架构：

- Web Dashboard：提供演示界面。
- Application Services：编排消息处理、回复生成、记忆更新、跟进任务。
- Domain Modules：封装 message、candidate memory、job agent、reply generator 等业务逻辑。
- LLM Client：统一封装模型调用。
- Storage：封装 SQLite 读写。
- Scheduler：扫描和触发候选人未回复跟进任务。

### 1.1 总体流程图

```mermaid
flowchart LR
    A["消息输入<br/>候选人当前消息"] --> B["Message 模块<br/>校验与入库"]
    B --> C["Candidate Memory<br/>读取历史记忆"]
    C --> D["Job Agent<br/>读取职位策略"]
    D --> E["Reply Generator<br/>组装 Prompt"]
    E --> F["LLM Client<br/>OpenAI / DeepSeek / Mock"]
    F --> G["生成 AI 回复"]
    G --> H["Storage<br/>保存 conversations"]
    H --> I["Memory Updater<br/>更新候选人记忆"]
    I --> J["Follow-up Scheduler<br/>创建或更新跟进任务"]
    J --> K["Web Dashboard<br/>展示回复和任务"]
```

### 1.2 自动跟进流程图

```mermaid
flowchart TD
    A["APScheduler 定时扫描"] --> B["读取 due follow_up_tasks"]
    B --> C{"候选人是否已有新消息?"}
    C -- "是" --> D["取消或跳过跟进任务"]
    C -- "否" --> E["读取职位 Agent 与候选人记忆"]
    E --> F["生成跟进 Prompt"]
    F --> G["LLM 生成跟进话术"]
    G --> H["保存 AI 跟进消息"]
    H --> I["更新 follow_up_tasks 状态"]
    I --> J["Dashboard 展示待发送跟进"]
```

### 1.3 候选人记忆流程图

```mermaid
flowchart TD
    A["新一轮对话完成"] --> B["读取最近 N 条聊天记录"]
    B --> C["抽取结构化候选人信息"]
    C --> D["合并旧记忆摘要"]
    D --> E["保存 candidate_memory"]
    E --> F["下一轮回复时作为 Prompt 上下文"]
```

## 2. 技术选型

### 2.1 Python

选择原因：

- 适合 AI Agent、LLM API、调度任务和数据处理。
- 招聘自动化项目的核心逻辑用 Python 实现最自然。
- 面试展示中更容易体现后端模块化、Prompt 工程和 Agent 编排能力。

### 2.2 Streamlit 或 FastAPI

推荐 MVP 使用 Streamlit：

- 两天内可以快速做出可交互界面。
- 无需额外前端工程。
- 适合演示职位配置、候选人聊天、AI 回复和跟进任务。

FastAPI 适合后续扩展：

- 更标准的后端 API 架构。
- 适合接入真实招聘平台 Webhook。
- 可以作为第二阶段重构目标。

建议：MVP 使用 Streamlit，核心服务层保持框架无关。

### 2.3 SQLite

选择原因：

- 零部署，适合 GitHub Demo。
- 足够承载职位、候选人、聊天记录、记忆和跟进任务。
- 可以用标准 SQL 或轻量 ORM 管理。

### 2.4 OpenAI 或 DeepSeek API

OpenAI：

- 模型能力稳定，Prompt 遵循能力强。
- 适合展示 Agent 回复质量。

DeepSeek：

- 成本低，中文场景表现好。
- 对中文招聘对话友好。

建议：

- LLM Client 做统一抽象。
- 环境变量选择 Provider。
- 提供 Mock 模式，保证没有 API Key 也能跑通 Demo。

### 2.5 APScheduler

选择原因：

- 轻量、简单，适合单进程 MVP。
- 可以定时扫描 `follow_up_tasks`。
- 比 Celery、Redis Queue 更适合两天内完成。

### 2.6 LangGraph 可选

MVP 不建议强依赖 LangGraph。

原因：

- 当前流程是线性的：读取上下文、生成回复、保存、更新记忆、创建跟进。
- 引入 LangGraph 会增加学习和维护成本。
- 面试展示时可以在文档中说明后续可升级为 LangGraph 工作流。

可选升级方向：

- 将回复生成、候选人打标、记忆更新、跟进策略拆成 LangGraph 节点。
- 支持人工审核节点和异常回退节点。

## 3. 模块拆分

### 3.1 message 模块

职责：

- 接收候选人消息。
- 校验职位、候选人和消息内容。
- 保存用户消息到 conversations。
- 提供最近聊天记录查询能力。

建议文件：

- `src/message/service.py`
- `src/message/schemas.py`

### 3.2 candidate memory 模块

职责：

- 读取候选人历史记忆。
- 根据新对话更新候选人摘要。
- 维护候选人关键信息字段。
- 为 Prompt 提供简短上下文。

建议文件：

- `src/memory/service.py`
- `src/memory/prompts.py`

### 3.3 job agent 模块

职责：

- 管理职位 Agent 配置。
- 提供职位信息、回复风格、话术策略、禁忌话术。
- 为 Reply Generator 提供 Agent Profile。

建议文件：

- `src/job_agent/service.py`
- `src/job_agent/schemas.py`

### 3.4 llm client 模块

职责：

- 封装 OpenAI、DeepSeek、Mock 调用。
- 统一输入输出格式。
- 处理 API Key、超时、错误和重试。

建议文件：

- `src/llm/client.py`
- `src/llm/providers.py`
- `src/llm/mock.py`

### 3.5 reply generator 模块

职责：

- 组装职位 Agent Prompt。
- 组装跟进 Prompt。
- 调用 LLM Client。
- 解析结构化输出。

建议文件：

- `src/reply/service.py`
- `src/reply/prompts.py`

### 3.6 follow-up scheduler 模块

职责：

- 创建跟进任务。
- 扫描到期任务。
- 判断候选人是否有新回复。
- 生成跟进话术。
- 更新任务状态。

建议文件：

- `src/followup/service.py`
- `src/followup/scheduler.py`

### 3.7 storage 模块

职责：

- 初始化 SQLite 数据库。
- 管理表结构。
- 提供 Repository 方法。
- 隔离 SQL 与业务逻辑。

建议文件：

- `src/storage/db.py`
- `src/storage/repositories.py`
- `src/storage/schema.sql`

### 3.8 web dashboard 模块

职责：

- 提供 Streamlit 演示界面。
- 创建职位、候选人、Agent 配置。
- 模拟候选人消息。
- 展示 AI 回复、聊天记录、候选人记忆和跟进任务。

建议文件：

- `src/web/streamlit_app.py`

## 4. 数据库设计

### 4.1 candidates

候选人基础信息。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INTEGER PRIMARY KEY | 候选人 ID |
| name | TEXT NOT NULL | 候选人姓名 |
| phone | TEXT | 手机号，MVP 可选 |
| email | TEXT | 邮箱，MVP 可选 |
| source | TEXT | 候选人来源 |
| status | TEXT | 当前状态，如 new、chatting、interviewing、rejected |
| created_at | TEXT | 创建时间 |
| updated_at | TEXT | 更新时间 |

### 4.2 jobs

职位基础信息。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INTEGER PRIMARY KEY | 职位 ID |
| title | TEXT NOT NULL | 职位名称 |
| company | TEXT | 公司名称 |
| location | TEXT | 工作地点 |
| salary_range | TEXT | 薪资范围 |
| job_description | TEXT | 岗位职责 |
| requirements | TEXT | 任职要求 |
| status | TEXT | open、closed |
| created_at | TEXT | 创建时间 |
| updated_at | TEXT | 更新时间 |

### 4.3 job_agents

每个职位对应的智能体配置。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INTEGER PRIMARY KEY | Agent ID |
| job_id | INTEGER NOT NULL | 关联 jobs.id |
| agent_name | TEXT NOT NULL | Agent 名称 |
| reply_style | TEXT | 回复风格 |
| strategy | TEXT | 话术策略 |
| forbidden_topics | TEXT | 禁止内容 |
| follow_up_interval_hours | INTEGER | 默认跟进间隔 |
| is_active | INTEGER | 是否启用 |
| created_at | TEXT | 创建时间 |
| updated_at | TEXT | 更新时间 |

### 4.4 conversations

候选人聊天记录。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INTEGER PRIMARY KEY | 消息 ID |
| candidate_id | INTEGER NOT NULL | 关联 candidates.id |
| job_id | INTEGER NOT NULL | 关联 jobs.id |
| role | TEXT NOT NULL | candidate、assistant、recruiter、system |
| content | TEXT NOT NULL | 消息内容 |
| message_type | TEXT | normal、follow_up、summary |
| llm_provider | TEXT | openai、deepseek、mock |
| prompt_version | TEXT | Prompt 版本 |
| created_at | TEXT | 创建时间 |

### 4.5 candidate_memory

候选人独立记忆。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INTEGER PRIMARY KEY | 记忆 ID |
| candidate_id | INTEGER NOT NULL | 关联 candidates.id |
| job_id | INTEGER NOT NULL | 关联 jobs.id |
| summary | TEXT | 候选人聊天摘要 |
| profile_json | TEXT | 结构化画像 JSON |
| concerns | TEXT | 候选人关注点 |
| next_actions | TEXT | 下一步建议 |
| last_conversation_id | INTEGER | 记忆更新到哪条消息 |
| updated_at | TEXT | 更新时间 |

### 4.6 follow_up_tasks

未回复跟进任务。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INTEGER PRIMARY KEY | 任务 ID |
| candidate_id | INTEGER NOT NULL | 关联 candidates.id |
| job_id | INTEGER NOT NULL | 关联 jobs.id |
| conversation_id | INTEGER | 触发该任务的最后一条 AI 消息 |
| status | TEXT NOT NULL | pending、done、cancelled、failed |
| due_at | TEXT NOT NULL | 应触发时间 |
| last_checked_at | TEXT | 最近检查时间 |
| generated_message | TEXT | 已生成的跟进话术 |
| created_at | TEXT | 创建时间 |
| updated_at | TEXT | 更新时间 |

### 4.7 建议索引

| 表 | 索引 | 目的 |
| --- | --- | --- |
| conversations | candidate_id, job_id, created_at | 查询候选人职位下的聊天历史 |
| candidate_memory | candidate_id, job_id | 快速读取候选人记忆 |
| follow_up_tasks | status, due_at | 扫描到期任务 |
| job_agents | job_id, is_active | 获取职位启用 Agent |

## 5. Prompt 策略设计

### 5.1 职位 Agent Prompt 模板

```text
你是一个招聘聊天助手，正在代表招聘人员与候选人沟通。

【职位信息】
职位名称：{job_title}
公司名称：{company}
工作地点：{location}
薪资范围：{salary_range}
岗位职责：
{job_description}
任职要求：
{requirements}

【回复风格】
{reply_style}

【话术策略】
{strategy}

【禁止内容】
以下内容不能出现在回复中，也不能做出承诺：
{forbidden_topics}

【候选人历史记忆】
{candidate_memory}

【最近聊天记录】
{recent_conversations}

【候选人当前消息】
{current_message}

【输出要求】
请只输出 JSON，字段如下：
{
  "reply": "给候选人的自然语言回复，语气礼貌、简洁、符合职位策略",
  "intent": "候选人意图，例如 salary_question、interview_time、job_detail、not_interested、unknown",
  "need_human_review": false,
  "memory_updates": {
    "summary_delta": "本轮对话新增的重要记忆",
    "concerns": "候选人关注点",
    "next_actions": "建议招聘人员下一步动作"
  }
}

限制：
1. 不要编造职位信息。
2. 如果职位信息中没有答案，请说明可以帮候选人进一步确认。
3. 不要承诺录用、薪资最终结果或面试必过。
4. 不要输出 Markdown。
5. 回复内容控制在 120 字以内，除非候选人要求详细说明。
```

### 5.2 跟进 Prompt 模板

```text
你是一个招聘跟进助手。候选人在上一轮沟通后暂未回复，请生成一条礼貌、低打扰的跟进消息。

【职位信息】
{job_title} / {company} / {location}

【职位 Agent 策略】
回复风格：{reply_style}
话术策略：{strategy}
禁止内容：{forbidden_topics}

【候选人记忆】
{candidate_memory}

【上一轮聊天】
{last_conversation}

【输出要求】
请只输出 JSON：
{
  "follow_up_message": "跟进话术",
  "reason": "为什么这样跟进"
}

限制：
1. 不要催促或施压。
2. 不要重复发送完全相同的话。
3. 不要承诺录用、薪资最终结果或特殊待遇。
4. 内容控制在 80 字以内。
```

### 5.3 候选人总结 Prompt 模板

```text
请根据候选人与招聘助手的聊天记录，生成招聘人员可读的候选人沟通总结。

【职位信息】
{job_info}

【聊天记录】
{conversation_history}

【已有记忆】
{candidate_memory}

【输出要求】
请只输出 JSON：
{
  "summary": "候选人整体情况摘要",
  "match_points": ["匹配点"],
  "risk_points": ["风险点或待确认点"],
  "candidate_concerns": ["候选人关注点"],
  "next_actions": ["建议下一步动作"]
}
```

## 6. 项目目录结构

```text
chat_automation/
  README.md
  requirements.txt
  .env.example
  .gitignore
  config/
    settings.example.yaml
  docs/
    PRD.md
    TDD.md
    demo_script.md
  scripts/
    init_db.py
    seed_demo_data.py
    run_streamlit.ps1
  src/
    __init__.py
    app.py
    config.py
    message/
      __init__.py
      service.py
      schemas.py
    memory/
      __init__.py
      service.py
      prompts.py
    job_agent/
      __init__.py
      service.py
      schemas.py
    llm/
      __init__.py
      client.py
      providers.py
      mock.py
    reply/
      __init__.py
      service.py
      prompts.py
    followup/
      __init__.py
      service.py
      scheduler.py
    storage/
      __init__.py
      db.py
      repositories.py
      schema.sql
    web/
      __init__.py
      streamlit_app.py
  tests/
    test_prompt_builder.py
    test_storage.py
    test_followup.py
  planning/
    PRD.md
    TDD.md
    TASKS.md
```

## 7. 运行方式设计

### 7.1 Streamlit MVP

预期命令：

```text
streamlit run src/web/streamlit_app.py
```

Dashboard 页面：

- 职位管理
- Agent 配置
- 候选人列表
- 聊天模拟
- 候选人记忆
- 跟进任务

### 7.2 环境变量

`.env.example` 应包含：

```text
LLM_PROVIDER=mock
OPENAI_API_KEY=
OPENAI_MODEL=
DEEPSEEK_API_KEY=
DEEPSEEK_MODEL=
DATABASE_URL=sqlite:///data/chat_automation.db
FOLLOW_UP_INTERVAL_HOURS=24
```

## 8. 测试策略

MVP 测试重点：

- Prompt 是否包含职位信息、候选人记忆、当前消息和禁止内容。
- Storage 是否能初始化数据库并完成基础 CRUD。
- Follow-up 是否能筛选 due tasks。
- Mock LLM 是否能保证无 API Key 时项目可运行。
- Reply Generator 是否能解析 JSON 输出或降级为纯文本回复。

不在 MVP 阶段强求：

- 真实 LLM 响应质量自动评估。
- 端到端浏览器测试。
- 高并发压力测试。
- 外部平台集成测试。

