import json

import pytest

from src.config import Settings
from src.llm.client import LLMClient, build_provider
from src.llm.mock import MockProvider
from src.llm.providers import (
    DeepSeekProvider,
    LLMProviderError,
    OpenAIProvider,
    ProviderNotImplementedError,
)


def make_settings(provider: str = "mock", openai_key: str = "", deepseek_key: str = "") -> Settings:
    return Settings(
        app_name="Test",
        app_env="test",
        llm_provider=provider,
        openai_api_key=openai_key,
        openai_model="test-openai-model",
        deepseek_api_key=deepseek_key,
        deepseek_model="test-deepseek-model",
        database_url="sqlite:///:memory:",
        follow_up_interval_hours=24,
    )


def test_mock_provider_returns_stable_json():
    client = LLMClient.from_settings(make_settings("mock"))

    raw_response = client.generate("候选人当前消息：你好")
    response = json.loads(raw_response)

    assert response["reply"] == "您好，这个岗位仍在招聘中。方便简单介绍一下您的相关经验和当前求职意向吗？"
    assert response["intent"] == "unknown"
    assert response["need_human_review"] is False
    assert "memory_updates" in response


def test_build_provider_uses_mock():
    provider = build_provider(make_settings("mock"))

    assert isinstance(provider, MockProvider)


def test_build_provider_uses_openai_skeleton():
    provider = build_provider(make_settings("openai", openai_key="test-key"))

    assert isinstance(provider, OpenAIProvider)
    assert provider.config.model == "test-openai-model"


def test_build_provider_uses_deepseek_skeleton():
    provider = build_provider(make_settings("deepseek", deepseek_key="test-key"))

    assert isinstance(provider, DeepSeekProvider)
    assert provider.config.model == "test-deepseek-model"


def test_openai_provider_has_clear_missing_key_error():
    provider = build_provider(make_settings("openai"))

    with pytest.raises(LLMProviderError, match="OPENAI_API_KEY"):
        provider.generate("hello")


def test_deepseek_provider_has_clear_missing_key_error():
    provider = build_provider(make_settings("deepseek"))

    with pytest.raises(LLMProviderError, match="DEEPSEEK_API_KEY"):
        provider.generate("hello")


def test_real_provider_skeletons_have_clear_not_implemented_error():
    provider = build_provider(make_settings("openai", openai_key="test-key"))

    with pytest.raises(ProviderNotImplementedError, match="not implemented"):
        provider.generate("hello")


def test_client_rejects_empty_prompt():
    client = LLMClient.from_settings(make_settings("mock"))

    with pytest.raises(ValueError, match="prompt cannot be empty"):
        client.generate("   ")

