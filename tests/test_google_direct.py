import asyncio
from unittest.mock import AsyncMock

import httpx
import pytest

from app.config import GOOGLE_OPENAI_URL, Settings
from app.services.llm_service import (
    LLMConfigurationError, _request_translation, validate_provider_choice,
)


def test_google_direct_requires_own_key():
    with pytest.raises(ValueError, match="GOOGLE_CLOUD_API_KEY"):
        Settings(_env_file=None, google_direct=True, google_cloud_api_key=None)


def test_google_direct_routes_and_model_ids():
    settings = Settings(
        _env_file=None, google_direct=True, google_cloud_api_key="example",
        reference_llm_model="google/gemini-3-flash-preview",
        reference_llm_base_url="https://example.invalid",
    )
    assert settings.reference_llm_base_url == GOOGLE_OPENAI_URL
    assert settings.reference_llm_model == "gemini-3-flash-preview"
    with pytest.raises(LLMConfigurationError):
        validate_provider_choice("openrouter", settings, "openai/gpt-5")
    provider = validate_provider_choice("openrouter", settings, "google/gemini-4-argon")[0]
    assert provider.base_url == GOOGLE_OPENAI_URL
    client = AsyncMock()
    client.post.return_value = httpx.Response(
        200, request=httpx.Request("POST", GOOGLE_OPENAI_URL),
        json={"choices": [{"message": {"content": "OK"}}]},
    )
    messages = [{"role": "user", "content": "test"}]
    asyncio.run(_request_translation(client, provider, messages, 0, 10))
    kwargs = client.post.call_args.kwargs
    assert kwargs["json"]["model"] == "gemini-4-argon"
    assert "HTTP-Referer" not in kwargs["headers"]
    client.post.return_value = httpx.Response(200, json={"candidates": [{
        "content": {"parts": [{"text": "OK"}]},
        "groundingMetadata": {"webSearchQueries": ["test"]},
    }]})
    result = asyncio.run(_request_translation(
        client, provider, messages, 0, 10, tools=[{"type": "openrouter:web_search"}],
    ))
    assert result["web_search_requests"] == 1
    assert client.post.call_args.kwargs["json"]["tools"] == [{"google_search": {}}]
