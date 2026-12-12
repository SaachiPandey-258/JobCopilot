"""Recorded-response tests for LLM retry, fallback, and validated caching."""

import asyncio
import json
import random

import httpx
import pytest
from pydantic import BaseModel

import app.llm.client as llm_module
from app.core.config import settings
from app.llm.client import HostedOrLocalLLMClient, _QuotaTracker


class LLMResult(BaseModel):
    value: str


@pytest.fixture()
def isolated_llm(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.host == "generativelanguage.googleapis.com":
            model = request.url.path.split("/models/", maxsplit=1)[1].split(":", maxsplit=1)[0]
            if model == "primary-model" and len(requests) == 1:
                return httpx.Response(
                    503,
                    json={"error": "temporarily unavailable"},
                    headers={"x-ratelimit-reset-tokens": "4s"},
                )
            if model == "primary-model" and len(requests) == 2:
                return httpx.Response(429, json={"error": "rate limited"})
            if model == "primary-model":
                return httpx.Response(503, json={"error": "temporarily unavailable"})
            if model == "fallback-model":
                return httpx.Response(
                    200,
                    json={"candidates": [{"content": {"parts": [{"text": '{"value":"ok"}'}]}}]},
                )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"value":"groq-ok"}'}}]},
        )

    original_async_client = httpx.AsyncClient

    def mock_async_client(*, timeout: float) -> httpx.AsyncClient:
        return original_async_client(transport=httpx.MockTransport(handler), timeout=timeout)

    monkeypatch.setattr(httpx, "AsyncClient", mock_async_client)
    monkeypatch.setattr(llm_module, "_quota", _QuotaTracker())
    monkeypatch.setattr(llm_module, "_last_request_at", None)
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "llm_model", "primary-model")
    monkeypatch.setattr(settings, "gemini_model", "primary-model")
    monkeypatch.setattr(settings, "gemini_fallback_model", "fallback-model")
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(settings, "groq_api_key", "test-groq-key")
    monkeypatch.setattr(settings, "groq_model", "groq-model")
    monkeypatch.setattr(settings, "llm_retry_attempts", 3)
    monkeypatch.setattr(settings, "llm_retry_base_delay_seconds", 0.5)
    monkeypatch.setattr(settings, "llm_retry_jitter_seconds", 0.25)
    monkeypatch.setattr(settings, "llm_min_call_interval_seconds", 0.0)
    return requests


@pytest.mark.asyncio
async def test_retries_transient_statuses_falls_back_and_caches_success(
    isolated_llm: list[httpx.Request],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    delays: list[float] = []

    async def record_sleep(delay: float) -> None:
        delays.append(delay)

    monkeypatch.setattr(asyncio, "sleep", record_sleep)
    monkeypatch.setattr(random, "uniform", lambda start, end: 0.1)
    client = HostedOrLocalLLMClient("gemini")

    result = await client.generate_structured(
        system_prompt="system",
        user_prompt="content hash input",
        schema=LLMResult,
        user_id="user-1",
    )
    assert result == LLMResult(value="ok")
    assert client.last_outcome == "success"
    assert not client.last_cache_hit
    assert [request.url.host for request in isolated_llm] == [
        "generativelanguage.googleapis.com",
        "generativelanguage.googleapis.com",
        "generativelanguage.googleapis.com",
        "generativelanguage.googleapis.com",
    ]
    assert [request.url.path.split("/models/", maxsplit=1)[1].split(":", maxsplit=1)[0]
            for request in isolated_llm] == [
        "primary-model",
        "primary-model",
        "primary-model",
        "fallback-model",
    ]
    assert delays == [4.1, 1.1]

    cached = await client.generate_structured(
        system_prompt="system",
        user_prompt="content hash input",
        schema=LLMResult,
        user_id="user-1",
    )
    assert cached == result
    assert client.last_outcome == "success"
    assert client.last_cache_hit
    assert len(isolated_llm) == 4
    assert llm_module._quota.cache_key("user-1", "system", "prompt", "LLMResult") != (
        llm_module._quota.cache_key("user-2", "system", "prompt", "LLMResult")
    )


@pytest.mark.asyncio
async def test_invalid_json_is_reported_and_not_cached(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": '{"unexpected":true}'}]}}]},
        )

    original_async_client = httpx.AsyncClient

    def mock_async_client(*, timeout: float) -> httpx.AsyncClient:
        return original_async_client(transport=httpx.MockTransport(handler), timeout=timeout)

    monkeypatch.setattr(httpx, "AsyncClient", mock_async_client)
    monkeypatch.setattr(llm_module, "_quota", _QuotaTracker())
    monkeypatch.setattr(llm_module, "_last_request_at", None)
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "llm_model", "primary-model")
    monkeypatch.setattr(settings, "gemini_model", "primary-model")
    monkeypatch.setattr(settings, "gemini_fallback_model", "fallback-model")
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(settings, "groq_api_key", "")
    monkeypatch.setattr(settings, "llm_retry_attempts", 1)
    monkeypatch.setattr(settings, "llm_min_call_interval_seconds", 0.0)
    client = HostedOrLocalLLMClient("gemini")

    result = await client.generate_structured(
        system_prompt="system",
        user_prompt="invalid response",
        schema=LLMResult,
        user_id="user-1",
    )
    assert result is None
    assert client.last_outcome == "invalid_json"
    assert llm_module._quota._cache == {}


@pytest.mark.asyncio
async def test_agent_provider_call_is_single_attempt_and_output_limited(
    isolated_llm: list[httpx.Request],
) -> None:
    client = HostedOrLocalLLMClient("gemini")

    result = await client.generate_structured(
        system_prompt="system",
        user_prompt="bounded draft action",
        schema=LLMResult,
        user_id="agent-user",
        max_provider_attempts=1,
        max_output_tokens=96,
    )

    assert result is None
    assert client.last_outcome == "failed_after_retries"
    assert len(isolated_llm) == 1
    request_payload = json.loads(isolated_llm[0].content)
    assert request_payload["generationConfig"]["maxOutputTokens"] == 96
