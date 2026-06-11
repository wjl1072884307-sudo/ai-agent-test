# 系统架构说明

## 1. 架构目标

AI 招聘自动回复 Agent 的架构目标是用尽量小的 MVP 范围展示完整 Agent 闭环：

- 根据职位策略生成候选人回复。
- 为每个候选人维护独立记忆。
- 保存完整聊天记录。
- 在候选人未回复时生成跟进任务和跟进话术。
- 通过 Streamlit 做本地可视化演示。

系统采用轻量分层架构，避免把业务逻辑写死在页面里。

## 2. 总体架构

```mermaid
flowchart LR
    A["Streamlit Dashboard"] --> B["RecruitmentAutoReplyApp"]
    B --> C["Message Service"]
    B --> D["Job Agent Service"]
    B --> E["Reply Generator"]
    B --> F["Candidate Memory Service"]
    B --> G["Follow-up Service"]
    C --> H["Repository"]
    D --> H
    E --> I["LLM Client"]
    F --> H
    G --> H
    H --> J["SQLite"]
    I --> K["Mock / OpenAI / DeepSeek"]
```

## 3. 自动回复流程

```mermaid
sequenceDiagram
    participant UI as Streamlit
    participant App as RecruitmentAutoReplyApp
    participant Msg as MessageService
    participant Agent as JobAgentService
    participant Reply as ReplyGenerator
    participant LLM as LLMClient
    participant Mem as CandidateMemoryService
    participant DB as SQLite

    UI->>App: candidate_id, job_id, message
    App->>Agent: get_active_agent(create_if_missing=True)
    Agent->>DB: read/create job_agent
    App->>Msg: save_candidate_message
    Msg->>DB: insert conversation(candidate)
    App->>Reply: generate_reply
    Reply->>DB: read job, agent, memory, recent messages
    Reply->>LLM: generate(prompt)
    LLM-->>Reply: JSON response
    App->>Msg: save_ai_reply
    Msg->>DB: insert conversation(assistant)
    App->>Mem: update_from_llm_response
    Mem->>DB: upsert candidate_memory
    App-->>UI: reply, messages, memory
```

## 4. 跟进流程

```mermaid
sequenceDiagram
    participant UI as Streamlit
    participant FU as FollowUpService
    participant Reply as ReplyGenerator
    participant Msg as MessageService
    participant DB as SQLite

    UI->>FU: process_due_task(task_id)
    FU->>DB: read follow_up_task
    FU->>DB: check candidate message after AI reply
    alt candidate replied
        FU->>DB: update task status=cancelled
    else no reply
        FU->>Reply: generate_follow_up
        Reply->>DB: read job, agent, memory
        Reply-->>FU: follow-up JSON/text
        FU->>Msg: save_ai_reply(message_type=follow_up)
        Msg->>DB: insert conversation(assistant)
        FU->>DB: update task status=done
    end
```

## 5. 数据模型

核心表：

| 表 | 说明 |
| --- | --- |
| `jobs` | 职位基础信息 |
| `job_agents` | 每个职位的 Agent 配置 |
| `candidates` | 候选人基础信息 |
| `conversations` | 候选人和 AI 的聊天记录 |
| `candidate_memory` | 候选人在某个职位下的独立记忆 |
| `follow_up_tasks` | 未回复跟进任务 |

关键关系：

- `job_agents.job_id -> jobs.id`
- `conversations.candidate_id -> candidates.id`
- `conversations.job_id -> jobs.id`
- `candidate_memory(candidate_id, job_id)` 唯一
- `follow_up_tasks.conversation_id` 指向触发跟进的 AI 消息

## 6. 模块边界

| 模块 | 说明 |
| --- | --- |
| `src/app.py` | 自动回复主流程编排层 |
| `src/config.py` | 环境变量和默认配置加载 |
| `src/storage/` | SQLite 初始化和 Repository |
| `src/job_agent/` | 职位 Agent 创建、读取、更新 |
| `src/message/` | 消息校验、保存和最近聊天查询 |
| `src/memory/` | 候选人记忆读取、合并和摘要更新 |
| `src/reply/` | Prompt 构建和 LLM 调用 |
| `src/llm/` | Mock、OpenAI、DeepSeek Provider 抽象 |
| `src/followup/` | 跟进任务创建、扫描、取消和触发 |
| `src/web/` | Streamlit Dashboard |

## 7. Prompt 策略

职位回复 Prompt 包含：

- 职位信息
- 回复风格
- 话术策略
- 禁止内容
- 候选人历史记忆
- 最近聊天记录
- 候选人当前消息
- JSON 输出格式

跟进 Prompt 包含：

- 职位信息
- 职位 Agent 策略
- 候选人记忆
- 上一轮 AI 消息
- 低打扰跟进约束

## 8. MVP 取舍

选择 Streamlit、SQLite 和 Mock LLM 是为了保证项目能在面试场景中快速运行。

当前没有实现：

- 真实外部招聘平台集成
- 真实消息发送
- 多租户权限
- 生产级调度和队列

这些能力可以在不破坏现有模块边界的前提下继续扩展。

