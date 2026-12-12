"""Authentication routes: signup, login, logout, /me, and Google OIDC."""

import hmac
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_csrf
from app.auth.models import Session, User
from app.auth.oidc import OIDCClient, build_pkce_challenge, get_oidc_client
from app.auth.schemas import AuthResponse, LoginRequest, SignupRequest, UserResponse
from app.auth.security import (
    DUMMY_PASSWORD_HASH,
    SESSION_COOKIE_NAME,
    clear_auth_cookies,
    generate_csrf_token,
    generate_session_id,
    hash_password,
    hash_session_id,
    set_auth_cookies,
    unsign_session_id,
    verify_password,
)
from app.auth.throttle import check_throttle, clear_account_throttle, record_failure
from app.core.config import settings
from app.db.session import get_db
from app.onboarding.models import UserPreferences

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
    """Resolve client IP, trusting X-Forwarded-For only for configured proxy hops."""
    hops = settings.trusted_proxy_hops
    if hops > 0:
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            parts = [p.strip() for p in forwarded.split(",") if p.strip()]
            if parts:
                idx = max(0, len(parts) - hops)
                return parts[idx]
    if request.client:
        return request.client.host
    return "unknown"


async def _revoke_existing_session(request: Request, db: AsyncSession) -> None:
    """Revoke any existing session carried by the request before issuing a new one."""
    raw_cookie = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_cookie:
        return
    raw_token = unsign_session_id(raw_cookie)
    if not raw_token:
        return
    token_hash = hash_session_id(raw_token)
    existing = (
        await db.execute(select(Session).where(Session.id == token_hash))
    ).scalar_one_or_none()
    if existing is not None and existing.revoked_at is None:
        existing.revoked_at = datetime.now(UTC)


async def _create_session(
    request: Request, db: AsyncSession, user: User
) -> tuple[str, Session]:
    """Rotate any prior session and create a new session hashed at rest."""
    await _revoke_existing_session(request, db)
    now = datetime.now(UTC)
    raw_token = generate_session_id()
    session = Session(
        id=hash_session_id(raw_token),
        user_id=user.id,
        csrf_token=generate_csrf_token(),
        expires_at=now + timedelta(hours=settings.session_ttl_hours),
        created_at=now,
    )
    db.add(session)
    await db.commit()
    return raw_token, session


def _oidc_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.secret_key, salt="jc-oidc-state")


@router.post("/auth/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(
    payload: SignupRequest,
    request: Request,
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

    raw_token, session = await _create_session(request, db, user)
    set_auth_cookies(response, raw_token, session.csrf_token)
    return AuthResponse(user=_to_user_response(user), csrf_token=session.csrf_token)


@router.post("/auth/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    """Authenticate with email and password, with equalized timing and progressive throttling."""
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

    # Always run Argon2id verification to equalize timing for unknown or passwordless accounts.
    target_hash = (
        user.password_hash if user is not None and user.password_hash else DUMMY_PASSWORD_HASH
    )
    password_ok = verify_password(payload.password, target_hash)
    if user is None or user.password_hash is None or not password_ok:
        await record_failure(db, email=normalized_email, ip=ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    await clear_account_throttle(db, email=normalized_email, ip=ip)
    raw_token, session = await _create_session(request, db, user)
    set_auth_cookies(response, raw_token, session.csrf_token)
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
async def me(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Return the authenticated user's profile and onboarding status."""
    prefs = (
        await db.execute(select(UserPreferences).where(UserPreferences.user_id == user.id))
    ).scalar_one_or_none()
    resp = _to_user_response(user)
    resp.onboarding_completed = bool(prefs and prefs.onboarding_completed)
    return resp


@router.get("/auth/google/login")
async def google_login(
    oidc: OIDCClient = Depends(get_oidc_client),
) -> RedirectResponse:
    """Initiate Google OIDC sign-in with signed state, nonce, and PKCE challenge."""
    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(24)
    code_verifier = secrets.token_urlsafe(48)
    code_challenge = build_pkce_challenge(code_verifier)
    auth_url = oidc.get_authorization_url(
        state=state, nonce=nonce, code_challenge=code_challenge
    )

    redirect = RedirectResponse(url=auth_url, status_code=status.HTTP_302_FOUND)
    redirect.set_cookie(
        key=OIDC_STATE_COOKIE,
        value=_oidc_serializer().dumps(
            {"state": state, "nonce": nonce, "code_verifier": code_verifier}
        ),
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
    """Handle Google OIDC callback with state, nonce, PKCE, and non-silent merge."""
    raw_state = request.cookies.get(OIDC_STATE_COOKIE)
    if not raw_state:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing OIDC state")

    try:
        stored = _oidc_serializer().loads(raw_state, max_age=600)
    except (BadSignature, SignatureExpired) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired OIDC state"
        ) from exc

    if not isinstance(stored, dict):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OIDC state")

    stored_state = str(stored.get("state", ""))
    stored_nonce = str(stored.get("nonce", ""))
    code_verifier = str(stored.get("code_verifier", ""))
    if not stored_state or not hmac.compare_digest(stored_state, state):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OIDC state mismatch")
    if not stored_nonce or not code_verifier:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Incomplete OIDC state")

    info = await oidc.exchange_code(
        code, code_verifier=code_verifier, expected_nonce=stored_nonce
    )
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

    raw_token, session = await _create_session(request, db, user)
    redirect = RedirectResponse(
        url=f"{settings.frontend_url}/app",
        status_code=status.HTTP_302_FOUND,
    )
    redirect.delete_cookie(key=OIDC_STATE_COOKIE, path="/")
    set_auth_cookies(redirect, raw_token, session.csrf_token)
    return redirect
