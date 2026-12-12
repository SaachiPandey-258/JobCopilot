"""LLM client with local/rules fallbacks, quota caps, retries, and validated caching."""

import asyncio
import hashlib
import logging
import random
import time
from datetime import UTC, date
from typing import Literal, Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import settings

T = TypeVar("T", bound=BaseModel)
LLMOutcome = Literal["not_called", "success", "failed_after_retries", "invalid_json", "skipped"]
logger = logging.getLogger(__name__)
_request_lock = asyncio.Lock()
_last_request_at: float | None = None


class LLMClient(Protocol):
    """Interface for structured JSON generation with Pydantic validation."""

    @property
    def is_external(self) -> bool:
        """True if text leaves the host (requires PII redaction)."""
        ...

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
        user_id: str,
        max_provider_attempts: int | None = None,
        max_output_tokens: int | None = None,
    ) -> T | None:
        """Return a validated Pydantic model or None to fall back to rules-only."""
        ...


class _QuotaTracker:
    """In-memory daily per-user and global call counter + content-hash cache."""

    def __init__(self) -> None:
        self._day: date = date.today()
        self._global_calls: int = 0
        self._user_calls: dict[str, int] = {}
        self._cache: dict[str, str] = {}

    def _rollover(self) -> None:
        today = date.today()
        if today != self._day:
            self._day = today
            self._global_calls = 0
            self._user_calls.clear()

    def allow_call(self, user_id: str) -> bool:
        self._rollover()
        if self._global_calls >= settings.llm_daily_global_cap:
            return False
        return self._user_calls.get(user_id, 0) < settings.llm_daily_user_cap

    def record_call(self, user_id: str) -> None:
        self._rollover()
        self._global_calls += 1
        self._user_calls[user_id] = self._user_calls.get(user_id, 0) + 1

    def cache_key(
        self,
        user_id: str,
        system_prompt: str,
        user_prompt: str,
        schema_name: str,
    ) -> str:
        raw = f"{user_id}\n{schema_name}\n{system_prompt}\n{user_prompt}".encode()
        return hashlib.sha256(raw).hexdigest()

    def get_cached(self, key: str) -> str | None:
        return self._cache.get(key)

    def set_cached(self, key: str, value: str) -> None:
        if len(self._cache) > 512:
            self._cache.clear()
        self._cache[key] = value


_quota = _QuotaTracker()


async def _pace_request() -> None:
    global _last_request_at
    interval = settings.llm_min_call_interval_seconds
    if interval <= 0:
        return
    async with _request_lock:
        now = time.monotonic()
        if _last_request_at is not None:
            remaining = interval - (now - _last_request_at)
            if remaining > 0:
                await asyncio.sleep(remaining)
                now = time.monotonic()
        _last_request_at = now


def _provider_retry_delay(response: httpx.Response) -> float:
    delays: list[float] = []
    for header in ("retry-after", "x-ratelimit-reset-tokens"):
        value = response.headers.get(header, "").strip().casefold()
        if value.endswith("s"):
            value = value[:-1]
        try:
            delay = float(value)
        except ValueError:
            continue
        if delay >= 0:
            delays.append(delay)
    return min(60.0, max(delays, default=0.0))


class RulesOnlyLLMClient:
    """No-op LLM client that immediately triggers rules-only parsing."""

    @property
    def is_external(self) -> bool:
        return False

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
        user_id: str,
        max_provider_attempts: int | None = None,
        max_output_tokens: int | None = None,
    ) -> T | None:
        del (
            system_prompt,
            user_prompt,
            schema,
            user_id,
            max_provider_attempts,
            max_output_tokens,
        )
        return None


class HostedOrLocalLLMClient:
    """HTTP-backed LLM client for Ollama, Gemini, or Groq."""

    def __init__(self, provider: str) -> None:
        self._provider = provider
        self.last_outcome: LLMOutcome = "not_called"
        self.last_cache_hit = False
        self.last_provider_call_count = 0

    @property
    def is_external(self) -> bool:
        return self._provider in {"gemini", "groq"}

    def _model_chain(self) -> list[tuple[str, str]]:
        if self._provider == "ollama":
            return [("ollama", settings.ollama_model)]

        chain: list[tuple[str, str]] = []
        if self._provider == "gemini":
            if settings.gemini_api_key:
                chain.append(("gemini", settings.llm_model or settings.gemini_model))
                if settings.gemini_fallback_model != chain[0][1]:
                    chain.append(("gemini", settings.gemini_fallback_model))
            if settings.groq_api_key:
                chain.append(("groq", settings.groq_model))
        elif self._provider == "groq":
            if settings.groq_api_key:
                chain.append(("groq", settings.llm_model or settings.groq_model))
            if settings.gemini_api_key:
                chain.append(("gemini", settings.gemini_model))
                if settings.gemini_fallback_model != settings.gemini_model:
                    chain.append(("gemini", settings.gemini_fallback_model))
        return chain

    async def _raw_complete(
        self,
        provider: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int | None,
    ) -> str | None:
        await _pace_request()
        async with httpx.AsyncClient(timeout=20.0) as client:
            if provider == "ollama":
                response = await client.post(
                    f"{settings.ollama_base_url}/api/chat",
                    json={
                        "model": model,
                        "stream": False,
                        "format": "json",
                        **(
                            {"options": {"num_predict": max_output_tokens}}
                            if max_output_tokens is not None
                            else {}
                        ),
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                response.raise_for_status()
                content = response.json().get("message", {}).get("content", "")
                return content if isinstance(content, str) else None

            if provider == "gemini":
                response = await client.post(
                    "https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{model}:generateContent?key={settings.gemini_api_key}",
                    json={
                        "systemInstruction": {"parts": [{"text": system_prompt}]},
                        "contents": [{"parts": [{"text": user_prompt}]}],
                        "generationConfig": {
                            "responseMimeType": "application/json",
                            **(
                                {"maxOutputTokens": max_output_tokens}
                                if max_output_tokens is not None
                                else {}
                            ),
                        },
                    },
                )
                response.raise_for_status()
                candidates = response.json().get("candidates", [])
                if not candidates:
                    return None
                parts = candidates[0].get("content", {}).get("parts", [])
                if not parts:
                    return None
                content = parts[0].get("text")
                return content if isinstance(content, str) else None

            if provider == "groq":
                response = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                    json={
                        "model": model,
                        "response_format": {"type": "json_object"},
                        **(
                            {"max_completion_tokens": max_output_tokens}
                            if max_output_tokens is not None
                            else {}
                        ),
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                response.raise_for_status()
                choices = response.json().get("choices", [])
                if not choices:
                    return None
                content = choices[0].get("message", {}).get("content", "")
                return content if isinstance(content, str) else None
        return None

    async def _generate_from_model(
        self,
        *,
        provider: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
        user_id: str,
        max_attempts: int,
        max_output_tokens: int | None,
    ) -> T | None:
        for attempt in range(max_attempts):
            if not _quota.allow_call(user_id):
                logger.warning("LLM daily call cap reached; skipping provider %s", provider)
                self.last_outcome = "skipped"
                return None
            _quota.record_call(user_id)
            self.last_provider_call_count += 1
            try:
                raw = await self._raw_complete(
                    provider,
                    model,
                    system_prompt,
                    user_prompt,
                    max_output_tokens,
                )
            except httpx.HTTPStatusError as exc:
                status_code = exc.response.status_code
                if status_code in {429, 503} and attempt + 1 < max_attempts:
                    backoff = max(
                        _provider_retry_delay(exc.response),
                        min(
                            8.0,
                            settings.llm_retry_base_delay_seconds * (2**attempt),
                        ),
                    )
                    backoff += random.uniform(0, settings.llm_retry_jitter_seconds)
                    logger.warning(
                        "LLM provider %s model %s returned HTTP %s; retrying",
                        provider,
                        model,
                        status_code,
                    )
                    await asyncio.sleep(backoff)
                    continue
                logger.warning(
                    "LLM provider %s model %s failed with HTTP %s",
                    provider,
                    model,
                    status_code,
                )
                self.last_outcome = "failed_after_retries"
                return None
            except httpx.RequestError as exc:
                logger.warning(
                    "LLM provider %s model %s request failed (%s)",
                    provider,
                    model,
                    type(exc).__name__,
                )
                self.last_outcome = "failed_after_retries"
                return None

            if not raw:
                logger.warning(
                    "LLM provider %s model %s returned an empty response",
                    provider,
                    model,
                )
                self.last_outcome = "failed_after_retries"
                return None
            try:
                result = schema.model_validate_json(raw)
                self.last_outcome = "success"
                return result
            except ValidationError:
                logger.warning(
                    "LLM provider %s model %s returned invalid structured data",
                    provider,
                    model,
                )
                self.last_outcome = "invalid_json"
                return None
        return None

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
        user_id: str,
        max_provider_attempts: int | None = None,
        max_output_tokens: int | None = None,
    ) -> T | None:
        self.last_outcome = "not_called"
        self.last_cache_hit = False
        self.last_provider_call_count = 0
        cache_key = _quota.cache_key(user_id, system_prompt, user_prompt, schema.__name__)
        cached = _quota.get_cached(cache_key)
        if cached is not None:
            try:
                cached_result = schema.model_validate_json(cached)
                self.last_outcome = "success"
                self.last_cache_hit = True
                return cached_result
            except ValidationError:
                logger.warning("Discarding invalid cached LLM response for %s", schema.__name__)

        remaining_attempts = max_provider_attempts
        for provider, model in self._model_chain():
            if remaining_attempts is not None and remaining_attempts <= 0:
                break
            attempts_for_model = (
                settings.llm_retry_attempts
                if remaining_attempts is None
                else min(settings.llm_retry_attempts, remaining_attempts)
            )
            attempts_before_model = self.last_provider_call_count
            result = await self._generate_from_model(
                provider=provider,
                model=model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema=schema,
                user_id=user_id,
                max_attempts=attempts_for_model,
                max_output_tokens=max_output_tokens,
            )
            if result is not None:
                _quota.set_cached(cache_key, result.model_dump_json())
                self.last_outcome = "success"
                return result
            if remaining_attempts is not None:
                remaining_attempts -= (
                    self.last_provider_call_count - attempts_before_model
                )
        if self.last_outcome == "not_called":
            self.last_outcome = "skipped"
        return None


def get_llm_client() -> LLMClient:
    """FastAPI dependency returning the configured LLMClient."""
    if settings.llm_provider == "rules_only":
        return RulesOnlyLLMClient()
    return HostedOrLocalLLMClient(settings.llm_provider)


def utc_today_iso() -> str:
    return date.today().isoformat() if UTC else ""
