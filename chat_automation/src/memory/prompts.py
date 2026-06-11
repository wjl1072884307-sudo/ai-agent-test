from __future__ import annotations

from typing import Any

from src.reply.prompts import format_conversations


MEMORY_PROMPT_VERSION = "candidate-memory-v1"


def build_memory_update_prompt(
    existing_memory: dict[str, Any] | None,
    recent_conversations: list[dict[str, Any]],
) -> str:
    return f"""你是一个招聘候选人记忆整理助手。请根据已有候选人记忆和最近聊天记录，更新候选人摘要。

【已有候选人记忆】
{format_memory(existing_memory)}

【最近聊天记录】
{format_conversations(recent_conversations)}

【输出要求】
请只输出 JSON：
{{
  "summary": "候选人当前情况摘要",
  "profile_json": {{
    "skills": [],
    "expectations": [],
    "availability": ""
  }},
  "concerns": "候选人关注点",
  "next_actions": "建议招聘人员下一步动作"
}}

限制：
1. 不要编造聊天记录中没有的信息。
2. 如果信息缺失，请保留为空字符串或空数组。
3. 摘要控制在 120 字以内。"""


def format_memory(memory: dict[str, Any] | None) -> str:
    if not memory:
        return "暂无候选人记忆。"

    parts = [
        f"摘要：{memory.get('summary') or '未提供'}",
        f"画像：{memory.get('profile_json') or '未提供'}",
        f"关注点：{memory.get('concerns') or '未提供'}",
        f"下一步：{memory.get('next_actions') or '未提供'}",
    ]
    return "\n".join(parts)

