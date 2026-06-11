# AI 招聘自动回复 Agent

一个面向招聘聊天场景的 Python AI Agent MVP。系统可以为不同职位配置不同的回复策略，为每位候选人维护独立聊天记忆，并在候选人未回复时生成低打扰跟进消息。

这个项目适合作为面试展示项目：它不依赖真实招聘平台，也不需要真实 LLM API Key，默认使用 Mock LLM 即可在本地跑通完整闭环。

## 功能亮点

- 职位 Agent：每个职位独立配置回复风格、话术策略、禁忌话术和跟进间隔。
- 候选人记忆：按 `candidate_id + job_id` 保存独立记忆摘要、关注点、下一步建议和结构化画像。
- 自动回复：读取职位信息、Agent 策略、候选人记忆和最近聊天记录后生成回复。
- 自动跟进：AI 回复后创建 pending follow-up task，候选人未回复时可手动触发跟进。
- 可运行 Demo：Streamlit Dashboard 支持职位、候选人、聊天、记忆和跟进任务演示。
- 工程化结构：核心逻辑拆分到 `src/` 服务层，Web 页面只负责展示和调用。

## 架构图

```mermaid
flowchart LR
    A["候选人消息"] --> B["Message Service<br/>保存输入"]
    B --> C["Candidate Memory<br/>读取历史记忆"]
    C --> D["Job Agent<br/>读取职位策略"]
    D --> E["Reply Generator<br/>组装 Prompt"]
    E --> F["LLM Client<br/>Mock / OpenAI / DeepSeek"]
    F --> G["AI 回复"]
    G --> H["Storage<br/>保存聊天记录"]
    H --> I["Memory Service<br/>更新候选人记忆"]
    I --> J["Follow-up Service<br/>创建跟进任务"]
    J --> K["Streamlit Dashboard"]
```

跟进流程：

```mermaid
flowchart TD
    A["Pending follow_up_task 到期"] --> B{"候选人是否已回复?"}
    B -- "是" --> C["任务取消"]
    B -- "否" --> D["读取职位 Agent 和候选人记忆"]
    D --> E["生成跟进 Prompt"]
    E --> F["LLM 生成跟进话术"]
    F --> G["保存 assistant follow_up 消息"]
    G --> H["任务标记 done"]
```

## 功能截图占位

GitHub 展示时可以在这里放 3 张截图：

- `docs/images/dashboard_jobs.png`：职位与 Agent 配置页
- `docs/images/dashboard_chat.png`：候选人聊天与 AI 回复页
- `docs/images/dashboard_followups.png`：跟进任务页

## 快速开始

### 1. 安装依赖

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. 初始化 Demo 数据并启动

```powershell
.\scripts\run_streamlit.ps1 -SeedDemoData
```

打开：

```text
http://localhost:8501
```

也可以分步执行：

```powershell
python scripts/init_db.py
python scripts/seed_demo_data.py
python -m streamlit run src/web/streamlit_app.py
```

## 环境变量

复制 `.env.example` 为 `.env` 后按需修改：

```powershell
copy .env.example .env
```

默认配置：

```text
LLM_PROVIDER=mock
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4o-mini
DEEPSEEK_API_KEY=
DEEPSEEK_MODEL=deepseek-chat
DATABASE_URL=sqlite:///data/chat_automation.db
FOLLOW_UP_INTERVAL_HOURS=24
APP_ENV=local
```

说明：

- 默认 `LLM_PROVIDER=mock`，不需要真实 API Key。
- OpenAI / DeepSeek Provider 当前保留接口骨架和清晰错误提示，方便后续扩展真实调用。
- SQLite 数据库默认写入 `data/chat_automation.db`，该文件已被 `.gitignore` 忽略。

## 演示脚本

完整 3-5 分钟面试演示步骤见：

- [docs/demo_script.md](docs/demo_script.md)

推荐演示路径：

1. 打开“职位与 Agent”，展示职位策略和禁忌话术。
2. 打开“候选人”，展示 Demo 候选人。
3. 打开“聊天”，输入候选人消息并生成 AI 回复。
4. 查看右侧候选人记忆。
5. 打开“跟进任务”，手动触发 pending 任务。

## 测试

```powershell
python -m pytest
```

当前测试覆盖：

- 配置加载
- SQLite 初始化
- Repository CRUD
- 职位 Agent 管理
- 消息保存与查询
- LLM Client 和 Mock Provider
- Prompt 构建
- 候选人记忆
- 自动回复主流程
- Follow-up Service

## 项目结构

```text
chat_automation/
  README.md
  requirements.txt
  .env.example
  config/
    settings.example.yaml
  data/
  docs/
    architecture.md
    demo_script.md
  planning/
    PRD.md
    TDD.md
    TASKS.md
  scripts/
    init_db.py
    seed_demo_data.py
    run_streamlit.ps1
  src/
    app.py
    config.py
    message/
    memory/
    job_agent/
    llm/
    reply/
    followup/
    storage/
    web/
  tests/
```

## 核心模块

| 模块 | 职责 |
| --- | --- |
| `src/app.py` | 自动回复主流程编排 |
| `src/job_agent/` | 职位 Agent 配置管理 |
| `src/message/` | 候选人消息和聊天历史 |
| `src/memory/` | 候选人记忆读取、合并和更新 |
| `src/reply/` | Prompt 构建和 LLM 回复生成 |
| `src/followup/` | 未回复跟进任务 |
| `src/llm/` | Mock / OpenAI / DeepSeek Provider 抽象 |
| `src/storage/` | SQLite schema、连接和 Repository |
| `src/web/` | Streamlit Dashboard |

## MVP 边界

已实现：

- 本地 Streamlit Demo
- SQLite 持久化
- Mock LLM 完整闭环
- 职位 Agent、候选人记忆、自动回复、手动跟进

暂不包含：

- 真实招聘平台接入
- 微信、短信、邮箱发送
- 多用户权限
- 生产级任务队列
- 向量数据库或 RAG
- LangGraph 工作流编排

## 后续扩展

- 接入 OpenAI / DeepSeek 真实 API。
- 增加 APScheduler 自动扫描到期跟进任务。
- 接入招聘平台 Webhook。
- 增加人工审核节点。
- 将线性流程升级为 LangGraph 工作流。

