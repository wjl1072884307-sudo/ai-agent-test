from __future__ import annotations

import json


class MockProvider:
    provider_name = "mock"

    def generate(self, prompt: str, **_: object) -> str:
        prompt_hint = prompt.strip().splitlines()[-1] if prompt.strip() else ""
        return json.dumps(
            {
                "reply": "您好，这个岗位仍在招聘中。方便简单介绍一下您的相关经验和当前求职意向吗？",
                "intent": "unknown",
                "need_human_review": False,
                "memory_updates": {
                    "summary_delta": f"候选人发送了新消息：{prompt_hint[:40]}",
                    "concerns": "",
                    "next_actions": "继续了解候选人的背景、意向和可面试时间。",
                },
            },
            ensure_ascii=False,
        )

