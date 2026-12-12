"""Small per-user sliding-window rate limit for the fit, upload and account endpoints.

The window lives in process memory, like the other per-process counters in this app. It stops
a signed-in user from hammering the endpoints. Model calls are separately capped per day in
the database (see app.agent.service.reserve_agent_call).
"""

import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable

from fastapi import Depends, HTTPException, status

from app.auth.dependencies import require_csrf
from app.auth.models import Session
from app.core.config import settings

WINDOW_SECONDS = 60.0
_hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)


def reset_rate_limits() -> None:
    _hits.clear()


def _check(user_id: str, bucket: str, limit: int) -> None:
    now = time.monotonic()
    window = _hits[(user_id, bucket)]
    while window and now - window[0] >= WINDOW_SECONDS:
        window.popleft()
    if len(window) >= limit:
        retry_after = max(1, int(WINDOW_SECONDS - (now - window[0])) + 1)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="You are doing that too quickly. Please wait a moment and try again.",
            headers={"Retry-After": str(retry_after)},
        )
    window.append(now)


def limited(bucket: str) -> Callable[[Session], Awaitable[Session]]:
    """Dependency: CSRF-checked session that is also rate limited for this bucket."""

    async def dependency(session: Session = Depends(require_csrf)) -> Session:
        limit = {
            "note": settings.fit_note_per_minute,
            "upload": settings.upload_per_minute,
            "account": settings.account_per_minute,
        }.get(bucket, settings.fit_check_per_minute)
        _check(session.user_id, bucket, limit)
        return session

    return dependency
