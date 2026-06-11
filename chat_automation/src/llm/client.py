from __future__ import annotations

from typing import Protocol

from src.config import Settings, settings
from src.llm.mock import MockProvider
from src.llm.providers import DeepSeekProvider, OpenAIProvider, ProviderConfig


class LLMProvider(Protocol):
    provider_name: str

    def generate(self, prompt: str, **kwargs: object) -> str:
        ...


class LLMClient:
    def __init__(self, provider: LLMProvider) -> None:
        self.provider = provider

    @classmethod
    def from_settings(cls, app_settings: Settings = settings) -> "LLMClient":
        provider = build_provider(app_settings)
        return cls(provider)

    def generate(self, prompt: str, **kwargs: object) -> str:
        if not prompt or not prompt.strip():
            raise ValueError("prompt cannot be empty")
        return self.provider.generate(prompt, **kwargs)


def build_provider(app_settings: Settings) -> LLMProvider:
    if app_settings.llm_provider == "openai":
        return OpenAIProvider(
            ProviderConfig(
                provider="openai",
                api_key=app_settings.openai_api_key,
                model=app_settings.openai_model,
            )
        )

    if app_settings.llm_provider == "deepseek":
        return DeepSeekProvider(
            ProviderConfig(
                provider="deepseek",
                api_key=app_settings.deepseek_api_key,
                model=app_settings.deepseek_model,
            )
        )

    return MockProvider()

