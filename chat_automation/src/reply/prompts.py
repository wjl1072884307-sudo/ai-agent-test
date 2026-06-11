from __future__ import annotations

from typing import Any


PROMPT_VERSION = "job-agent-v1"


def build_reply_prompt(
    job: dict[str, Any],
    agent: dict[str, Any],
    candidate_memory: str,
    recent_conversations: list[dict[str, Any]],
    current_message: str,
) -> str:
    return f"""你是一个招聘聊天助手，正在代表招聘人员与候选人沟通。

【职位信息】
职位名称：{_value(job, "title")}
公司名称：{_value(job, "company")}
工作地点：{_value(job, "location")}
薪资范围：{_value(job, "salary_range")}
岗位职责：
{_value(job, "job_description")}
任职要求：
{_value(job, "requirements")}

【回复风格】
{_value(agent, "reply_style")}

【话术策略】
{_value(agent, "strategy")}

【禁止内容】
以下内容不能出现在回复中，也不能做出承诺：
{_value(agent, "forbidden_topics")}

【候选人历史记忆】
{candidate_memory or "暂无候选人记忆。"}

【最近聊天记录】
{format_conversations(recent_conversations)}

【候选人当前消息】
{current_message}

【输出要求】
请只输出 JSON，字段如下：
{{
  "reply": "给候选人的自然语言回复，语气礼貌、简洁、符合职位策略",
  "intent": "候选人意图，例如 salary_question、interview_time、job_detail、not_interested、unknown",
  "need_human_review": false,
  "memory_updates": {{
    "summary_delta": "本轮对话新增的重要记忆",
    "concerns": "候选人关注点",
    "next_actions": "建议招聘人员下一步动作"
  }}
}}

限制：
1. 不要编造职位信息。
2. 如果职位信息中没有答案，请说明可以帮候选人进一步确认。
3. 不要承诺录用、薪资最终结果或面试必过。
4. 不要输出 Markdown。
5. 回复内容控制在 120 字以内，除非候选人要求详细说明。"""


def build_follow_up_prompt(
    job: dict[str, Any],
    agent: dict[str, Any],
    candidate_memory: str,
    last_conversation: dict[str, Any],
) -> str:
    return f"""你是一个招聘跟进助手。候选人在上一轮沟通后暂未回复，请生成一条礼貌、低打扰的跟进消息。

【职位信息】
{_value(job, "title")} / {_value(job, "company")} / {_value(job, "location")}

【职位 Agent 策略】
回复风格：{_value(agent, "reply_style")}
话术策略：{_value(agent, "strategy")}
禁止内容：{_value(agent, "forbidden_topics")}

【候选人记忆】
{candidate_memory or "暂无候选人记忆。"}

【上一轮聊天】
{format_conversation(last_conversation)}

【输出要求】
请只输出 JSON：
{{
  "follow_up_message": "跟进话术",
  "reason": "为什么这样跟进"
}}

限制：
1. 不要催促或施压。
2. 不要重复发送完全相同的话。
3. 不要承诺录用、薪资最终结果或特殊待遇。
4. 内容控制在 80 字以内。"""


def build_summary_prompt(
    job: dict[str, Any],
    candidate_memory: str,
    conversation_history: list[dict[str, Any]],
) -> str:
    return f"""请根据候选人与招聘助手的聊天记录，生成招聘人员可读的候选人沟通总结。

【职位信息】
职位名称：{_value(job, "title")}
公司名称：{_value(job, "company")}
工作地点：{_value(job, "location")}
薪资范围：{_value(job, "salary_range")}
岗位职责：{_value(job, "job_description")}
任职要求：{_value(job, "requirements")}

【聊天记录】
{format_conversations(conversation_history)}

【已有记忆】
{candidate_memory or "暂无候选人记忆。"}

【输出要求】
请只输出 JSON：
{{
  "summary": "候选人整体情况摘要",
  "match_points": ["匹配点"],
  "risk_points": ["风险点或待确认点"],
  "candidate_concerns": ["候选人关注点"],
  "next_actions": ["建议下一步动作"]
}}"""


def format_conversations(conversations: list[dict[str, Any]]) -> str:
    if not conversations:
        return "暂无聊天记录。"
    return "\n".join(format_conversation(message) for message in conversations)


def format_conversation(message: dict[str, Any]) -> str:
    role = _value(message, "role")
    content = _value(message, "content")
    return f"{role}: {content}"


def _value(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    return str(value) if value not in {None, ""} else "未提供"

