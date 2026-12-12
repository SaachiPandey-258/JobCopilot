"""Postgres-backed progressive throttling keyed on email+IP and per-IP."""

import math
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import AuthThrottle
from app.auth.security import ensure_utc

WINDOW_SECONDS = 900  # 15-minute rolling window
FREE_ATTEMPTS = 3
BACKOFF_SCHEDULE_SECONDS = (5, 15, 60, 300, 900)


def _account_ip_key(email: str, ip: str) -> str:
    return f"{email}|{ip}"


def compute_cooldown_seconds(failure_count: int) -> int:
    """Return cooldown in seconds for the given consecutive failure count."""
    if failure_count <= FREE_ATTEMPTS:
        return 0
    idx = min(failure_count - FREE_ATTEMPTS - 1, len(BACKOFF_SCHEDULE_SECONDS) - 1)
    return BACKOFF_SCHEDULE_SECONDS[idx]


async def check_throttle(
    db: AsyncSession,
    *,
    email: str,
    ip: str,
    now: datetime | None = None,
) -> int:
    """Return remaining cooldown seconds (>0 if throttled) across email+IP and IP."""
    current = now or datetime.now(UTC)
    acct_ip = _account_ip_key(email, ip)
    stmt = select(AuthThrottle).where(
        ((AuthThrottle.scope == "account_ip") & (AuthThrottle.key == acct_ip))
        | ((AuthThrottle.scope == "ip") & (AuthThrottle.key == ip))
    )
    rows = (await db.execute(stmt)).scalars().all()
    max_retry_after = 0
    for row in rows:
        if row.blocked_until is None:
            continue
        blocked_until = ensure_utc(row.blocked_until)
        if blocked_until > current:
            remaining = math.ceil((blocked_until - current).total_seconds())
            max_retry_after = max(max_retry_after, remaining)
    return max_retry_after


async def _record_scope_failure(
    db: AsyncSession,
    *,
    scope: str,
    key: str,
    now: datetime,
) -> None:
    stmt = select(AuthThrottle).where(AuthThrottle.scope == scope, AuthThrottle.key == key)
    row = (await db.execute(stmt)).scalar_one_or_none()
    if row is None:
        row = AuthThrottle(
            scope=scope,
            key=key,
            failure_count=1,
            window_started_at=now,
            blocked_until=None,
            updated_at=now,
        )
        db.add(row)
        return

    window_start = ensure_utc(row.window_started_at)
    if (now - window_start).total_seconds() > WINDOW_SECONDS:
        row.failure_count = 1
        row.window_started_at = now
        row.blocked_until = None
    else:
        row.failure_count += 1
        cooldown = compute_cooldown_seconds(row.failure_count)
        row.blocked_until = now + timedelta(seconds=cooldown) if cooldown > 0 else None
    row.updated_at = now


async def record_failure(
    db: AsyncSession,
    *,
    email: str,
    ip: str,
    now: datetime | None = None,
) -> None:
    """Record a failed login attempt for email+IP and client IP."""
    current = now or datetime.now(UTC)
    await _record_scope_failure(
        db, scope="account_ip", key=_account_ip_key(email, ip), now=current
    )
    await _record_scope_failure(db, scope="ip", key=ip, now=current)
    await db.commit()


async def clear_account_throttle(db: AsyncSession, *, email: str, ip: str) -> None:
    """Clear email+IP throttle state after a successful login."""
    await db.execute(
        delete(AuthThrottle).where(
            AuthThrottle.scope == "account_ip",
            AuthThrottle.key == _account_ip_key(email, ip),
        )
    )
    await db.commit()
