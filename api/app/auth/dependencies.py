"""FastAPI dependencies for session authentication and CSRF verification."""

from datetime import UTC, datetime

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.models import Session, User
from app.auth.security import (
    CSRF_HEADER_NAME,
    SESSION_COOKIE_NAME,
    ensure_utc,
    hash_session_id,
    unsign_session_id,
    verify_csrf_token,
)
from app.db.session import get_db


async def get_current_session(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Session:
    """Resolve and validate the current server-side session from the signed cookie."""
    raw_cookie = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_cookie:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )

    session_token = unsign_session_id(raw_cookie)
    if not session_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session",
        )

    session_hash = hash_session_id(session_token)
    stmt = (
        select(Session)
        .options(selectinload(Session.user))
        .where(Session.id == session_hash)
    )
    session = (await db.execute(stmt)).scalar_one_or_none()
    if session is None or session.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or revoked",
        )

    if ensure_utc(session.expires_at) <= datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired",
        )

    return session


async def get_current_user(
    session: Session = Depends(get_current_session),
) -> User:
    """Return the authenticated user for the current request."""
    return session.user


async def require_csrf(
    request: Request,
    session: Session = Depends(get_current_session),
) -> Session:
    """Enforce CSRF token header on state-changing authenticated requests."""
    provided = request.headers.get(CSRF_HEADER_NAME)
    if not verify_csrf_token(session.csrf_token, provided):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token",
        )
    return session
