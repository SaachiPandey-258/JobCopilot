"""LLMClient interface with content-hash caching, daily caps, and rules-only fallback."""

import contextlib
import hashlib
import json
from datetime import UTC, date
from typing import Protocol, TypeVar

import httpx
from pydantic import BaseModel

from app.core.config import settings

T = TypeVar("T", bound=BaseModel)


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

    def cache_key(self, system_prompt: str, user_prompt: str, schema_name: str) -> str:
        raw = f"{schema_name}\n{system_prompt}\n{user_prompt}".encode()
        return hashlib.sha256(raw).hexdigest()

    def get_cached(self, key: str) -> str | None:
        return self._cache.get(key)

    def set_cached(self, key: str, value: str) -> None:
        if len(self._cache) > 512:
            self._cache.clear()
        self._cache[key] = value


_quota = _QuotaTracker()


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
    ) -> T | None:
        return None


class HostedOrLocalLLMClient:
    """HTTP-backed LLM client for Ollama, Gemini, or Groq with retry & quota caps."""

    def __init__(self, provider: str) -> None:
        self._provider = provider

    @property
    def is_external(self) -> bool:
        return self._provider in {"gemini", "groq"}

    async def _raw_complete(self, system_prompt: str, user_prompt: str) -> str | None:
        async with httpx.AsyncClient(timeout=20.0) as client:
            if self._provider == "ollama":
                resp = await client.post(
                    f"{settings.ollama_base_url}/api/chat",
                    json={
                        "model": settings.ollama_model,
                        "stream": False,
                        "format": "json",
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                resp.raise_for_status()
                return str(resp.json().get("message", {}).get("content", ""))

            if self._provider == "gemini" and settings.gemini_api_key:
                url = (
                    "https://generativelanguage.googleapis.com/v1beta/models/"
                    f"gemini-2.0-flash:generateContent?key={settings.gemini_api_key}"
                )
                resp = await client.post(
                    url,
                    json={
                        "systemInstruction": {"parts": [{"text": system_prompt}]},
                        "contents": [{"parts": [{"text": user_prompt}]}],
                        "generationConfig": {"responseMimeType": "application/json"},
                    },
                )
                resp.raise_for_status()
                candidates = resp.json().get("candidates", [])
                if not candidates:
                    return None
                parts = candidates[0].get("content", {}).get("parts", [])
                return str(parts[0].get("text", "")) if parts else None

            if self._provider == "groq" and settings.groq_api_key:
                resp = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                    json={
                        "model": "llama-3.1-8b-instant",
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                resp.raise_for_status()
                choices = resp.json().get("choices", [])
                if not choices:
                    return None
                return str(choices[0].get("message", {}).get("content", ""))
        return None

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
        user_id: str,
    ) -> T | None:
        key = _quota.cache_key(system_prompt, user_prompt, schema.__name__)
        cached = _quota.get_cached(key)
        if cached is not None:
            with contextlib.suppress(Exception):
                return schema.model_validate_json(cached)

        if not _quota.allow_call(user_id):
            return None

        for _ in range(2):
            try:
                _quota.record_call(user_id)
                raw = await self._raw_complete(system_prompt, user_prompt)
                if not raw:
                    continue
                parsed = schema.model_validate(json.loads(raw))
                _quota.set_cached(key, parsed.model_dump_json())
                return parsed
            except Exception:
                continue
        return None


def get_llm_client() -> LLMClient:
    """FastAPI dependency returning the configured LLMClient."""
    if settings.llm_provider == "rules_only":
        return RulesOnlyLLMClient()
    return HostedOrLocalLLMClient(settings.llm_provider)


def utc_today_iso() -> str:
    return date.today().isoformat() if UTC else ""
