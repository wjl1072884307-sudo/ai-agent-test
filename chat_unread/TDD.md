# 桌面聊天未读消息分析 Agent — 技术设计文档 (TDD)

> 版本：v1.0 ｜ 创建：2026-06-09 ｜ 配套：PRD.md v1.0
> 项目目录：`E:\claude_memory\chat-unread-agent\`

## 目录

1. [设计概述](#1-设计概述)
2. [模块职责总览](#2-模块职责总览)
3. [各模块详细设计](#3-各模块详细设计)
4. [核心数据契约](#4-核心数据契约)
5. [异常处理策略](#5-异常处理策略)
6. [日志设计](#6-日志设计)
7. [测试方案](#7-测试方案)

---

## 1. 设计概述

### 1.1 设计目标
将 PRD 的功能需求落地为可实现的模块、类、接口契约。遵循三条原则：
- **单向依赖**：感知/操作/AI/存储互不直接调用，统一由 orchestrator 编排
- **数据契约先行**：用 pydantic 模型定义模块间传递的数据结构，杜绝接口错位
- **可独立测试**：每个模块可用静态样例图/文本独立验证，不强依赖真实聊天窗口

### 1.2 技术栈映射
| 层 | 技术 | 对应模块 |
|----|------|---------|
| 感知 | mss / pywin32 / OpenCV / PaddleOCR | capture, detector, ocr |
| 操作 | PyAutoGUI | automation |
| AI | Claude API + 规则 | ai.client / summarizer / extractor |
| 存储 | SQLite + SQLAlchemy | storage |
| 编排 | 自研 | orchestrator |
| 展示 | FastAPI / Streamlit | web |
| 基础 | pydantic-settings / structlog | config, observability |

### 1.3 分层架构
```
表现层:  web (Streamlit/FastAPI)
编排层:  orchestrator (流程主控)
能力层:  capture / detector / automation / ocr / ai
数据层:  storage (SQLite)
基础层:  config / observability (贯穿所有层)
```

---

## 2. 模块职责总览

| 模块 | 单一职责 | 不负责 |
|------|---------|--------|
| config | 加载/校验配置(API key/窗口标题/区域/阈值) | 任何业务逻辑 |
| capture | 定位窗口、截图，返回图像 | 图像内容理解 |
| detector | 从图像识别未读项与角标数字 | 截图、点击 |
| automation | 执行点击/滚动等 UI 动作 | 判断点哪里(由orchestrator给坐标) |
| ocr | 图像区域 → 文本块 | 文本语义理解 |
| ai.client | 统一 LLM 调用(重试/超时/计费) | 具体业务 prompt |
| ai.summarizer | 消息文本 → 中文摘要 | 调用细节(委托 client) |
| ai.extractor | OCR文本 → 结构化候选人 | 调用细节(委托 client) |
| storage | ORM 模型 + 增删查 | 业务编排 |
| orchestrator | 串联全流程、异常隔离、进度跟踪 | 具体能力实现 |
| web | 读库展示 + 触发扫描 | 直接操作感知层 |
| observability | 日志/指标封装 | 业务逻辑 |

---

## 3. 各模块详细设计

> 以下为类设计与接口契约，描述职责、方法签名、输入输出、异常，不含实现代码。

### 3.1 config

**类 `Settings`** (继承 pydantic BaseSettings)
- 职责：从 .env / regions.yaml 加载并校验配置
- 关键字段：`window_title`、`llm_api_key`、`llm_base_url`、`llm_model`、`regions_path`、`scroll_pages`、`badge_color_hsv_range`、`log_level`
- 方法：
  - `load_regions() -> Regions`：读取 regions.yaml 返回区域配置
  - `validate()`：启动时校验必填项，缺失即抛 `ConfigError`
- 输入：环境变量 / yaml 文件
- 输出：全局唯一 settings 实例
- 异常：`ConfigError`（缺 key、文件不存在、格式错误）

**类 `Regions`** (pydantic Model)
- 字段：`list_area`、`chat_area`、`card_area`（各为 bbox = x,y,w,h）

### 3.2 capture

**类 `WindowLocator`**
- 职责：按标题定位目标窗口，返回屏幕区域
- 方法：`find_window(title: str) -> WindowRect`
- 输出：`WindowRect{x,y,width,height,hwnd}`
- 异常：`WindowNotFoundError`（窗口不存在/最小化）

**类 `ScreenCapturer`**
- 职责：截图
- 方法：
  - `capture_window(rect: WindowRect) -> ndarray`：整窗截图
  - `capture_region(rect, bbox) -> ndarray`：区域截图
- 输入：窗口/区域坐标
- 输出：numpy BGR 图像
- 异常：`CaptureError`（截图失败/区域越界）

### 3.3 detector

**类 `UnreadDetector`**
- 职责：从列表区图像识别未读会话项
- 方法：`detect(list_img: ndarray) -> list[UnreadItem]`
- 处理：HSV 颜色阈值定位红点 → 形态学去噪 → 轮廓提取 → 回推所属行 bbox
- 输出：`UnreadItem{row_bbox, badge_bbox, click_point}` 列表
- 异常：`DetectionError`；空结果返回 `[]`（非异常）
- 降级：检测为空且配置降级 → 使用 regions 固定行高切分

**类 `BadgeCounter`**
- 职责：识别角标数字
- 方法：`count(badge_img: ndarray) -> int`
- 处理：放大 → 二值化 → OCR/模板匹配数字
- 输出：未读条数；识别失败返回 `1`（按"≥1"处理）
- 异常：内部捕获，不向上抛（降级返回1）

### 3.4 automation

**类 `UIController`**
- 职责：执行 UI 动作
- 方法：
  - `click(point: Point)`：点击绝对坐标
  - `scroll(area: bbox, pages: int)`：在聊天区滚动
  - `wait_render(ms: int)`：等待界面渲染
- 输入：坐标/页数
- 输出：无（副作用）
- 异常：`AutomationError`（坐标越界/点击失败）
- 安全：每次动作前校验坐标在屏内，动作间加固定延时，提供全局急停开关

### 3.5 ocr

**类 `OCRReader`**
- 职责：图像 → 文本块
- 方法：
  - `read(img: ndarray) -> list[TextBlock]`：返回文字+坐标
  - `read_plain(img: ndarray) -> str`：返回拼接纯文本(按位置排序)
- 输入：numpy 图像
- 输出：`TextBlock{text, bbox, confidence}` 列表 / 纯文本
- 异常：`OCRError`；低置信块标记但不丢弃
- 设计：OCR 引擎单例懒加载(初始化重，避免重复加载模型)

### 3.6 ai.client

**类 `LLMClient`**
- 职责：统一封装 LLM 调用
- 方法：`complete(prompt: str, system: str|None, max_tokens: int) -> LLMResult`
- 输出：`LLMResult{text, model, input_tokens, output_tokens, cost}`
- 异常：`LLMError`（超时/限流/认证失败）
- 设计：tenacity 指数退避重试3次；超时配置化；累计 token/成本计费

### 3.7 ai.summarizer

**类 `MessageSummarizer`**
- 职责：会话消息 → 中文摘要
- 方法：`summarize(messages: list[str]) -> Summary`
- 处理：拼接消息 → 套 prompt 模板 → 委托 LLMClient → 限长 ≤120 字
- 输出：`Summary{text, model, created_at}`
- 异常：捕获 `LLMError`，重试耗尽则返回空摘要并标记失败

### 3.8 ai.extractor

**类 `CandidateExtractor`**
- 职责：OCR 文本 → 结构化候选人
- 方法：`extract(ocr_text: str) -> Candidate`
- 处理：
  1. 规则层：正则抽电话/邮箱/年限等高确定字段
  2. LLM 层：对剩余字段(姓名/岗位/期望)结构化输出 JSON
  3. 合并：规则结果优先，LLM 兜底
- 输出：`Candidate{name, position, experience, contact, expectation, extra, raw_ocr, extracted_by}`
- 异常：LLM 失败时仅返回规则抽取结果，`extracted_by=rule`

### 3.9 storage

**类 `Database`**
- 职责：连接管理 + 建表 + 会话工厂
- 方法：`init()`、`session() -> Session`

**类 `ScanRepository` / `ConversationRepository`**
- 职责：增删查封装(仓储模式)
- 方法示例：
  - `create_scan() -> Scan`、`update_scan_progress(scan_id, processed)`
  - `save_conversation(conv, messages, summary, candidate)`：一次事务写入一个会话全部数据
  - `list_unread(limit) -> list[ConversationDTO]`
  - `get_detail(conv_id) -> ConversationDetailDTO`
  - `get_stats() -> StatsDTO`
- 异常：`StorageError`；写入用事务，失败回滚
- ORM 实体：Scan / Conversation / Message / Summary / Candidate (见 PRD 第6节)

### 3.10 orchestrator

**类 `ScanOrchestrator`**
- 职责：编排一次完整扫描，异常隔离，进度跟踪
- 方法：`run_scan(options) -> ScanResult`
- 流程：
  1. 创建 scan 记录(status=running)
  2. 定位窗口 + 截图(capture)
  3. 检测未读项 + 角标数(detector)
  4. 更新 scan.total；逐个未读项：
     - click → wait → 截聊天区 → OCR(automation+ocr)
     - summarize + extract(ai)
     - 事务写库(storage)
     - 更新进度；单项异常捕获后标记 read_failed 继续
  5. 标记 scan.done
- 输出：`ScanResult{scan_id, total, succeeded, failed}`
- 异常：窗口未找到 → 整体终止 status=failed；单会话异常 → 隔离不阻塞

### 3.11 web

**Streamlit 版** (`web/app.py`)
- 列表页：调用 `list_unread` + `get_stats` 渲染表格 + 「开始扫描」按钮(触发 orchestrator)
- 详情页：调用 `get_detail` 渲染消息/总结/候选人卡片

**FastAPI 版** (可选，前后端分离)
- 路由对应 PRD 第5节 6 个接口；扫描走后台任务(BackgroundTasks)
- 异常 → 统一错误响应中间件，映射 PRD 错误码

### 3.12 observability

**模块 `logging`**：structlog 配置，输出结构化 JSON 日志
**模块 `metrics`**：记录每步耗时、成功/失败计数、LLM 成本(MVP 可仅日志)

---

## 4. 核心数据契约 (pydantic 模型)

模块间传递的数据用统一模型，避免接口错位：

| 模型 | 字段 | 产出方 → 消费方 |
|------|------|----------------|
| `WindowRect` | x,y,width,height,hwnd | capture → detector/automation |
| `UnreadItem` | row_bbox, badge_bbox, click_point, unread_count | detector → orchestrator |
| `TextBlock` | text, bbox, confidence | ocr → ai |
| `Summary` | text, model, created_at | summarizer → storage |
| `Candidate` | name,position,experience,contact,expectation,extra,raw_ocr,extracted_by | extractor → storage |
| `ConversationDTO` | id,contact,unread_count,summary_snippet,scanned_at | storage → web |
| `ScanResult` | scan_id,total,succeeded,failed | orchestrator → web |

> 关键：`Candidate` 模型字段与 storage 的 candidates 表字段保持一致，单一事实来源。

---

## 5. 异常处理策略

### 5.1 异常分层

```
自定义异常基类 AgentError
├── ConfigError          配置缺失/格式错误      → 启动即失败，提示用户
├── WindowNotFoundError  窗口未找到            → 终止扫描，status=failed
├── CaptureError         截图失败              → 重试1次，仍失败终止
├── DetectionError       检测异常              → 记录，本次扫描终止
├── AutomationError      点击/滚动失败         → 跳过该会话
├── OCRError             OCR 失败             → 该会话标记 read_failed
├── LLMError             LLM 调用失败          → 重试3次，耗尽则留空
└── StorageError         写库失败              → 事务回滚，记录错误
```

### 5.2 处理原则

| 层级 | 策略 |
|------|------|
| 致命(config/window) | 快速失败，整体终止，明确提示用户 |
| 单会话级(ocr/automation/llm) | 隔离：捕获 → 标记该会话失败 → 继续下一个 |
| 可重试(capture/llm) | tenacity 指数退避；capture 1次，llm 3次 |
| 降级(badge/detection) | 角标识别失败→按≥1；检测为空→用固定区域 |

### 5.3 关键规则
- **单会话失败绝不阻塞整批**：orchestrator 对每个未读项 try/except 包裹
- **写库用事务**：一个会话的 消息+总结+候选人 要么全写入要么全回滚
- **所有异常必记日志**：含 scan_id、conversation 标识、异常类型、堆栈
- **全局急停**：automation 提供中断开关，防止误操作失控

---

## 6. 日志设计

### 6.1 技术与格式
- 库：structlog，输出结构化 JSON（便于检索/告警）
- 字段：`timestamp, level, module, event, scan_id, conversation, duration_ms, error_type, message`

### 6.2 日志级别约定
| 级别 | 用途 | 示例事件 |
|------|------|---------|
| DEBUG | 调试细节 | OCR 文本块坐标、HSV 阈值命中 |
| INFO | 流程节点 | scan_started, conversation_processed, scan_finished |
| WARNING | 降级/可恢复 | badge_count_fallback, llm_retry |
| ERROR | 单项失败 | conversation_read_failed, llm_failed |
| CRITICAL | 致命终止 | window_not_found, config_invalid |

### 6.3 关键埋点
- 每个扫描：开始/结束 + 总耗时 + 成功/失败计数
- 每个会话：点击→OCR→总结→抽取→写库 各步耗时
- 每次 LLM 调用：模型、token、耗时、成本
- 所有异常：类型 + 上下文 + 堆栈

### 6.4 输出
- 控制台 + 文件(`logs/agent.log`，按日期滚动)
- MVP 不接入 ELK，结构化 JSON 便于后续接入

---

## 7. 测试方案

### 7.1 测试分层

| 层级 | 范围 | 工具 | 数据 |
|------|------|------|------|
| 单元测试 | 单模块纯逻辑 | pytest | fixtures 样例图/文本 |
| 集成测试 | orchestrator 串联 | pytest + mock | mock 感知层，真 storage |
| 端到端 | 真实窗口跑通 | 手动 | 真聊天软件(脱敏账号) |

### 7.2 各模块测试要点

| 模块 | 测试方式 | 关键用例 |
|------|---------|---------|
| config | 单测 | 缺 key 抛 ConfigError；yaml 解析正确 |
| detector | 单测(样例图) | 已知未读截图能检出正确数量与坐标；无未读返回[] |
| badge_counter | 单测(样例图) | 数字1-99 识别；模糊角标降级返回1 |
| ocr | 单测(样例图) | 中文样例图文本准确率；空图返回[] |
| extractor | 单测(样例文本) | 含电话/邮箱文本正则命中；LLM mock 返回结构化 |
| summarizer | 单测(mock LLM) | 摘要≤120字；LLM失败返回空并标记 |
| automation | 单测(mock pyautogui) | 越界坐标抛异常；调用参数正确 |
| storage | 单测(临时SQLite) | 事务写入/回滚；查询 DTO 正确 |
| orchestrator | 集成(mock 感知+真storage) | 单会话失败不阻塞；进度更新正确 |
| web | 手动/快照 | 列表/详情渲染；触发扫描 |

### 7.3 测试数据 (fixtures)
- `tests/fixtures/` 存放脱敏样例截图：含未读列表图、单会话聊天图、候选人卡片图
- 样例 OCR 文本若干，覆盖完整/缺字段/异常格式
- 所有样例数据脱敏，姓名/电话用虚构值

### 7.4 验收标准 (对应 PRD)
- Day1：detector+ocr 单测通过，能从样例图输出未读数+文本
- Day2：orchestrator 集成测试通过；真实窗口端到端跑出 ≥1 会话完整结果并展示
- 覆盖率目标：核心模块(detector/extractor/storage) 行覆盖 ≥70%

### 7.5 Mock 策略
- LLM：mock LLMClient.complete 返回固定结构，避免测试耗费 API
- 感知层：集成测试用预置样例图替代真实截图
- pyautogui：mock 掉实际鼠标动作，仅校验调用参数

---

*文档结束 — TDD v1.0*
