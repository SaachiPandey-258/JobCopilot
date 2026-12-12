"""Authentication routes: signup, login, logout, /me, and Google OIDC."""

import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_csrf
from app.auth.models import Session, User
from app.auth.oidc import OIDCClient, get_oidc_client
from app.auth.schemas import AuthResponse, LoginRequest, SignupRequest, UserResponse
from app.auth.security import (
    clear_auth_cookies,
    generate_csrf_token,
    generate_session_id,
    hash_password,
    set_auth_cookies,
    verify_password,
)
from app.auth.throttle import check_throttle, clear_account_throttle, record_failure
from app.core.config import settings
from app.db.session import get_db

router = APIRouter(tags=["auth"])

OIDC_STATE_COOKIE = "jc_oidc_state"


def _to_user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        has_password=user.password_hash is not None,
        has_google=user.google_sub is not None,
        created_at=user.created_at,
    )


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


async def _create_session(db: AsyncSession, user: User) -> Session:
    now = datetime.now(UTC)
    session = Session(
        id=generate_session_id(),
        user_id=user.id,
        csrf_token=generate_csrf_token(),
        expires_at=now + timedelta(hours=settings.session_ttl_hours),
        created_at=now,
    )
    db.add(session)
    await db.commit()
    return session


def _oidc_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.secret_key, salt="jc-oidc-state")


@router.post("/auth/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(
    payload: SignupRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    """Create a new email-and-password account and sign the user in."""
    normalized_email = payload.email.strip().lower()
    existing = (
        await db.execute(select(User).where(User.email == normalized_email))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        name=payload.name.strip(),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    session = await _create_session(db, user)
    set_auth_cookies(response, session.id, session.csrf_token)
    return AuthResponse(user=_to_user_response(user), csrf_token=session.csrf_token)


@router.post("/auth/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    """Authenticate with email and password, subject to progressive throttling."""
    normalized_email = payload.email.strip().lower()
    ip = _client_ip(request)

    retry_after = await check_throttle(db, email=normalized_email, ip=ip)
    if retry_after > 0:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed attempts. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )

    user = (
        await db.execute(select(User).where(User.email == normalized_email))
    ).scalar_one_or_none()
    if user is None or user.password_hash is None or not verify_password(
        payload.password, user.password_hash
    ):
        await record_failure(db, email=normalized_email, ip=ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    await clear_account_throttle(db, email=normalized_email)
    session = await _create_session(db, user)
    set_auth_cookies(response, session.id, session.csrf_token)
    return AuthResponse(user=_to_user_response(user), csrf_token=session.csrf_token)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    session: Session = Depends(require_csrf),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Revoke the current server-side session and clear auth cookies."""
    session.revoked_at = datetime.now(UTC)
    await db.commit()
    clear_auth_cookies(response)


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)) -> UserResponse:
    """Return the authenticated user's profile."""
    return _to_user_response(user)


@router.get("/auth/google/login")
async def google_login(
    oidc: OIDCClient = Depends(get_oidc_client),
) -> RedirectResponse:
    """Initiate Google OIDC sign-in with a signed state cookie."""
    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(24)
    auth_url = oidc.get_authorization_url(state=state, nonce=nonce)

    redirect = RedirectResponse(url=auth_url, status_code=status.HTTP_302_FOUND)
    redirect.set_cookie(
        key=OIDC_STATE_COOKIE,
        value=_oidc_serializer().dumps({"state": state, "nonce": nonce}),
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=600,
        path="/",
    )
    return redirect


@router.get("/auth/google/callback")
async def google_callback(
    request: Request,
    code: str = Query(...),
    state: str = Query(...),
    db: AsyncSession = Depends(get_db),
    oidc: OIDCClient = Depends(get_oidc_client),
) -> RedirectResponse:
    """Handle Google OIDC callback without silently merging password accounts."""
    raw_state = request.cookies.get(OIDC_STATE_COOKIE)
    if not raw_state:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing OIDC state")

    try:
        stored = _oidc_serializer().loads(raw_state, max_age=600)
    except (BadSignature, SignatureExpired) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired OIDC state"
        ) from exc

    if not isinstance(stored, dict) or stored.get("state") != state:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OIDC state mismatch")

    info = await oidc.exchange_code(code)
    if not info.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Google email must be verified",
        )

    user = (
        await db.execute(select(User).where(User.google_sub == info.sub))
    ).scalar_one_or_none()

    if user is None:
        existing_by_email = (
            await db.execute(select(User).where(User.email == info.email))
        ).scalar_one_or_none()
        if existing_by_email is not None:
            # Never silently merge a Google sign-in into an existing password account.
            redirect = RedirectResponse(
                url=f"{settings.frontend_url}/login?error=account_exists_password",
                status_code=status.HTTP_302_FOUND,
            )
            redirect.delete_cookie(key=OIDC_STATE_COOKIE, path="/")
            return redirect

        user = User(
            email=info.email,
            name=info.name,
            google_sub=info.sub,
            password_hash=None,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

    session = await _create_session(db, user)
    redirect = RedirectResponse(
        url=f"{settings.frontend_url}/app",
        status_code=status.HTTP_302_FOUND,
    )
    redirect.delete_cookie(key=OIDC_STATE_COOKIE, path="/")
    set_auth_cookies(redirect, session.id, session.csrf_token)
    return redirect
