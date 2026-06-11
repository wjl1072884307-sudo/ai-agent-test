# AI 招聘自动回复 Agent 面试演示脚本

## 演示目标

用 3-5 分钟展示这个项目的核心闭环：

1. 每个职位拥有独立 Agent 配置。
2. 候选人消息可以自动生成 AI 回复。
3. 每个候选人拥有独立聊天记忆。
4. 候选人未回复时可以生成跟进任务并手动触发。

## 演示前准备

```powershell
python scripts/seed_demo_data.py
.\scripts\run_streamlit.ps1
```

如果希望启动前自动写入 Demo 数据：

```powershell
.\scripts\run_streamlit.ps1 -SeedDemoData
```

打开页面：

```text
http://localhost:8501
```

## 3-5 分钟演示流程

### 1. 项目定位

这是一个招聘聊天自动化 MVP。系统根据职位配置不同的 AI Agent，为候选人维护独立聊天记忆，并支持未回复后的自动跟进。当前 Demo 使用 Mock LLM，所以没有真实 API Key 也能完整跑通。

### 2. 展示职位与 Agent

打开“职位与 Agent”页签。

说明点：

- 职位包含名称、公司、地点、薪资、职责和要求。
- Agent 配置包含回复风格、话术策略、禁忌话术和跟进间隔。
- 不同职位可以拥有不同的话术策略。

可以现场修改一处配置，例如把回复风格改成“更简洁、偏技术沟通”，点击保存。

### 3. 展示候选人与聊天

打开“候选人”页签，确认 Demo 候选人已存在。

打开“聊天”页签：

- 选择 Demo 职位。
- 选择 Demo 候选人。
- 输入候选人消息，例如：

```text
我有 3 年 Python 后端经验，做过一点 LLM 应用，这个岗位主要技术栈是什么？
```

点击“发送并生成 AI 回复”。

说明点：

- 系统先保存候选人消息。
- 再读取职位 Agent、候选人记忆和最近聊天记录。
- 然后组装 Prompt 并调用 LLM Client。
- 最后保存 AI 回复并更新候选人记忆。

### 4. 展示候选人记忆

在聊天页右侧查看候选人记忆。

说明点：

- `summary` 保存候选人沟通摘要。
- `concerns` 保存候选人关注点。
- `next_actions` 给招聘人员下一步建议。
- `profile_json` 保存结构化画像，后续可以扩展为评分或推荐逻辑。

### 5. 展示跟进任务

打开“跟进任务”页签。

说明点：

- AI 回复后可以创建 pending follow-up task。
- 到期任务可以手动触发。
- 如果候选人在 AI 回复后已经有新消息，任务会自动取消。
- 如果候选人未回复，系统会生成一条低打扰跟进消息，并保存为 assistant 的 `follow_up` 消息。

点击“处理所有到期任务”或单个任务的“手动触发”，再回到聊天页查看新增 follow-up 消息。

## 结尾总结

这个 MVP 的重点不是做复杂平台，而是展示清晰的 Agent 工程结构：

- `job_agent` 负责职位策略。
- `message` 负责聊天记录。
- `memory` 负责候选人记忆。
- `reply` 负责 Prompt 和 LLM 回复。
- `followup` 负责未回复跟进。
- `storage` 负责 SQLite 持久化。
- `web` 负责 Streamlit 演示。

后续可以扩展真实招聘平台 Webhook、OpenAI / DeepSeek 真实调用、LangGraph 工作流和多用户权限。

