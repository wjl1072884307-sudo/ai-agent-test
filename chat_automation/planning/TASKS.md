# AI 招聘自动回复 Agent TASKS

## 任务拆分原则

- 每个任务控制在 100-300 行代码左右。
- 每个任务完成后都可以单独 git commit。
- 优先保证项目跑通，再增强体验和质量。
- 先实现 Mock LLM，确保没有 API Key 也能演示。
- Streamlit 只负责展示和调用服务，核心逻辑放在 `src/`。

## Task 01 - 初始化项目骨架

目标：创建项目基础目录、配置文件和 README 初稿。

输入：

- `planning/PRD.md`
- `planning/TDD.md`

输出文件：

- `README.md`
- `requirements.txt`
- `.env.example`
- `.gitignore`
- `src/__init__.py`
- `tests/`
- `docs/`
- `scripts/`
- `config/`

依赖任务：无

预估代码量：100-150 行

验收标准：

- 目录结构与 TDD 中设计一致。
- README 包含项目简介和本地运行占位说明。
- `.env.example` 不包含真实密钥。
- `python -m pytest` 可以执行，允许暂时没有测试或只有空测试。

## Task 02 - 配置加载模块

目标：实现环境变量和默认配置读取能力。

输入：

- `.env.example`
- `config/settings.example.yaml`

输出文件：

- `src/config.py`
- `tests/test_config.py`

依赖任务：Task 01

预估代码量：100-180 行

验收标准：

- 可以读取 `LLM_PROVIDER`、数据库路径、模型名称、跟进间隔。
- 未配置 API Key 时默认使用 mock provider。
- 测试覆盖默认值和环境变量覆盖。

## Task 03 - SQLite Schema 与数据库初始化

目标：实现 SQLite 表结构和初始化脚本。

输入：

- TDD 数据库设计

输出文件：

- `src/storage/schema.sql`
- `src/storage/db.py`
- `scripts/init_db.py`
- `tests/test_storage_init.py`

依赖任务：Task 02

预估代码量：150-250 行

验收标准：

- 初始化后生成 SQLite 数据库文件。
- 创建 `candidates`、`jobs`、`job_agents`、`conversations`、`candidate_memory`、`follow_up_tasks`。
- 重复执行初始化不会报错。
- 测试验证表存在。

## Task 04 - Storage Repository 基础 CRUD

目标：封装数据库读写，避免业务模块直接写 SQL。

输入：

- `src/storage/db.py`
- `src/storage/schema.sql`

输出文件：

- `src/storage/repositories.py`
- `tests/test_repositories.py`

依赖任务：Task 03

预估代码量：200-300 行

验收标准：

- 支持创建和查询职位。
- 支持创建和查询职位 Agent。
- 支持创建和查询候选人。
- 支持写入和读取聊天记录。
- 支持创建、查询、更新候选人记忆。
- 支持创建和查询跟进任务。

## Task 05 - Job Agent 模块

目标：实现职位 Agent 的配置管理服务。

输入：

- `src/storage/repositories.py`

输出文件：

- `src/job_agent/schemas.py`
- `src/job_agent/service.py`
- `tests/test_job_agent_service.py`

依赖任务：Task 04

预估代码量：120-220 行

验收标准：

- 可以为职位创建默认 Agent。
- 可以更新回复风格、话术策略、禁止内容和跟进间隔。
- 可以获取职位当前启用的 Agent。
- 当职位没有 Agent 时能给出清晰错误或创建默认配置。

## Task 06 - Message 模块

目标：实现候选人消息写入和聊天历史查询。

输入：

- `src/storage/repositories.py`

输出文件：

- `src/message/schemas.py`
- `src/message/service.py`
- `tests/test_message_service.py`

依赖任务：Task 04

预估代码量：120-220 行

验收标准：

- 可以保存候选人消息。
- 可以保存 AI 回复消息。
- 可以按 candidate_id 和 job_id 获取最近 N 条消息。
- 消息 role 只允许 candidate、assistant、recruiter、system。

## Task 07 - LLM Client 与 Mock Provider

目标：实现统一 LLM 调用接口和 Mock 模型。

输入：

- `src/config.py`

输出文件：

- `src/llm/client.py`
- `src/llm/providers.py`
- `src/llm/mock.py`
- `tests/test_llm_client.py`

依赖任务：Task 02

预估代码量：150-250 行

验收标准：

- `LLM_PROVIDER=mock` 时返回稳定 JSON。
- OpenAI 和 DeepSeek Provider 可以先实现接口骨架和清晰错误提示。
- LLM Client 对外暴露统一 `generate` 方法。
- 测试不依赖真实 API Key。

## Task 08 - Reply Generator Prompt 组装

目标：实现职位回复 Prompt、跟进 Prompt 和总结 Prompt 的构建。

输入：

- TDD Prompt 模板
- `src/job_agent/service.py`
- `src/message/service.py`

输出文件：

- `src/reply/prompts.py`
- `src/reply/service.py`
- `tests/test_prompt_builder.py`

依赖任务：Task 05、Task 06、Task 07

预估代码量：180-280 行

验收标准：

- Prompt 包含职位信息、Agent 策略、禁止内容、候选人记忆、最近聊天和当前消息。
- 跟进 Prompt 包含上一轮聊天和候选人记忆。
- 总结 Prompt 包含聊天历史。
- 测试验证关键字段被正确注入。

## Task 09 - Candidate Memory 模块

目标：实现候选人记忆读取、更新和摘要生成。

输入：

- `src/storage/repositories.py`
- `src/llm/client.py`
- `src/reply/prompts.py`

输出文件：

- `src/memory/prompts.py`
- `src/memory/service.py`
- `tests/test_memory_service.py`

依赖任务：Task 04、Task 07、Task 08

预估代码量：180-280 行

验收标准：

- 新候选人没有记忆时返回空摘要或默认上下文。
- 每轮 AI 回复后可以更新 memory summary。
- 支持保存 `profile_json`、`concerns`、`next_actions`。
- Mock LLM 下测试稳定通过。

## Task 10 - 自动回复主流程

目标：串联消息输入、记忆读取、Prompt 生成、LLM 回复、保存记录和记忆更新。

输入：

- `src/message/service.py`
- `src/job_agent/service.py`
- `src/memory/service.py`
- `src/reply/service.py`
- `src/llm/client.py`

输出文件：

- `src/app.py`
- `tests/test_reply_flow.py`

依赖任务：Task 05、Task 06、Task 07、Task 08、Task 09

预估代码量：180-300 行

验收标准：

- 输入 candidate_id、job_id、message 后返回 AI 回复。
- 候选人消息和 AI 回复都写入 conversations。
- candidate_memory 被创建或更新。
- Mock 模式下可以稳定完成完整流程。

## Task 11 - Follow-up Service

目标：实现未回复跟进任务的创建、扫描、取消和触发。

输入：

- `src/storage/repositories.py`
- `src/reply/service.py`
- `src/message/service.py`

输出文件：

- `src/followup/service.py`
- `tests/test_followup.py`

依赖任务：Task 04、Task 06、Task 08、Task 10

预估代码量：200-300 行

验收标准：

- AI 回复后可以创建 pending follow-up task。
- 可以查询 due tasks。
- 如果候选人在 AI 回复后有新消息，任务应取消或跳过。
- 如果候选人未回复，可以生成跟进话术并保存为 assistant follow_up 消息。

## Task 12 - APScheduler 集成

目标：用 APScheduler 定时扫描并触发到期跟进任务。

输入：

- `src/followup/service.py`

输出文件：

- `src/followup/scheduler.py`
- `tests/test_scheduler_config.py`

依赖任务：Task 11

预估代码量：100-180 行

验收标准：

- Scheduler 可以启动和关闭。
- 可以配置扫描间隔。
- 定时任务调用 follow-up service。
- 测试不需要真实等待很长时间。

## Task 13 - Streamlit Dashboard MVP

目标：实现可演示的 Web Dashboard。

输入：

- `src/app.py`
- `src/job_agent/service.py`
- `src/message/service.py`
- `src/followup/service.py`
- `src/storage/repositories.py`

输出文件：

- `src/web/streamlit_app.py`

依赖任务：Task 10、Task 11

预估代码量：250-300 行

验收标准：

- 可以创建职位。
- 可以配置职位 Agent。
- 可以创建候选人。
- 可以输入候选人消息并看到 AI 回复。
- 可以查看聊天历史和候选人记忆。
- 可以查看并手动触发 pending follow-up tasks。

## Task 14 - Demo 数据与运行脚本

目标：提供一键初始化 Demo 数据和运行入口。

输入：

- `src/storage/repositories.py`
- `src/web/streamlit_app.py`

输出文件：

- `scripts/seed_demo_data.py`
- `scripts/run_streamlit.ps1`
- `docs/demo_script.md`

依赖任务：Task 13

预估代码量：120-220 行

验收标准：

- 执行 seed 脚本后生成至少一个职位、一个 Agent、一个候选人。
- 运行脚本可以启动 Streamlit。
- `docs/demo_script.md` 包含 3-5 分钟面试演示步骤。

## Task 15 - README、测试与收尾

目标：补齐 GitHub 展示文档、测试和项目说明。

输入：

- 所有已完成代码
- `planning/PRD.md`
- `planning/TDD.md`

输出文件：

- `README.md`
- `docs/architecture.md`
- `docs/demo_script.md`
- `tests/`

依赖任务：Task 01 - Task 14

预估代码量：150-250 行

验收标准：

- README 包含项目介绍、架构图、功能截图占位、快速开始、环境变量、演示脚本。
- `pytest` 全部通过。
- Streamlit 可以本地启动。
- 无真实 API Key 或敏感信息。
- GitHub 项目首页能清晰体现 AI Agent、候选人记忆、职位 Agent 和自动跟进能力。

## 推荐提交顺序

1. `chore: initialize project structure`
2. `feat: add config and sqlite initialization`
3. `feat: add storage repositories`
4. `feat: add job agent and message services`
5. `feat: add llm client and prompt builder`
6. `feat: add candidate memory service`
7. `feat: add auto reply flow`
8. `feat: add follow-up service`
9. `feat: add streamlit dashboard`
10. `docs: add demo guide and architecture docs`

