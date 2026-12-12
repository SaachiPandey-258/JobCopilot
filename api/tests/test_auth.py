"""Tests for M1 authentication: signup, login, sessions, CSRF, throttling, and Google OIDC."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.models import Session, User
from app.auth.oidc import GoogleUserInfo, OIDCClient, get_oidc_client
from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app


class FakeOIDCClient(OIDCClient):
    """Deterministic fake Google OIDC client for tests."""

    def __init__(self, info: GoogleUserInfo | None = None) -> None:
        self._info = info or GoogleUserInfo(
            sub="google-sub-123",
            email="googleuser@example.com",
            email_verified=True,
            name="Google User",
        )

    def is_configured(self) -> bool:
        return True

    def get_authorization_url(self, state: str, nonce: str) -> str:
        return f"https://accounts.google.com/o/oauth2/v2/auth?state={state}&nonce={nonce}"

    async def exchange_code(self, code: str) -> GoogleUserInfo:
        return self._info


@pytest.fixture()
def auth_client() -> tuple[TestClient, async_sessionmaker[AsyncSession]]:
    """Provide a TestClient backed by an isolated in-memory SQLite async DB."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def init_models() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    import asyncio

    asyncio.run(init_models())

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as db_session:
            yield db_session

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    try:
        yield client, session_factory
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


def test_unauthenticated_me_returns_401(
    auth_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, _ = auth_client
    resp = client.get("/me")
    assert resp.status_code == 401


def test_signup_login_me_and_cookie_flags(
    auth_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, _ = auth_client
    resp = client.post(
        "/auth/signup",
        json={"name": "Saachi", "email": "Saachi@Example.com", "password": "strongpassword123"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["user"]["email"] == "saachi@example.com"
    assert data["user"]["has_password"] is True
    assert data["user"]["has_google"] is False
    assert data["csrf_token"]

    set_cookies = resp.headers.get_list("set-cookie")
    session_cookie_header = next(c for c in set_cookies if c.startswith("jc_session="))
    csrf_cookie_header = next(c for c in set_cookies if c.startswith("jc_csrf="))
    assert "HttpOnly" in session_cookie_header
    assert "SameSite=lax" in session_cookie_header.lower() or "samesite=lax" in session_cookie_header.lower()
    assert "HttpOnly" not in csrf_cookie_header

    me_resp = client.get("/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "saachi@example.com"


def test_cookie_secure_flag_env_configurable(
    auth_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = auth_client
    monkeypatch.setattr(settings, "cookie_secure", True)
    resp = client.post(
        "/auth/signup",
        json={"name": "Secure User", "email": "secure@example.com", "password": "strongpassword123"},
    )
    assert resp.status_code == 201
    set_cookies = resp.headers.get_list("set-cookie")
    session_cookie_header = next(c for c in set_cookies if c.startswith("jc_session="))
    assert "Secure" in session_cookie_header


def test_duplicate_signup_returns_409(
    auth_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, _ = auth_client
    payload = {"name": "Saachi", "email": "dup@example.com", "password": "strongpassword123"}
    assert client.post("/auth/signup", json=payload).status_code == 201
    assert client.post("/auth/signup", json=payload).status_code == 409


def test_wrong_password_and_progressive_throttling_per_account_and_ip(
    auth_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, _ = auth_client
    client.post(
        "/auth/signup",
        json={"name": "User", "email": "victim@example.com", "password": "correctpassword123"},
    )

    # First 4 wrong attempts from IP 1.1.1.1: 3 free + 4th triggers 5s cooldown
    for _ in range(4):
        r = client.post(
            "/auth/login",
            json={"email": "victim@example.com", "password": "wrong"},
            headers={"X-Forwarded-For": "1.1.1.1"},
        )
        assert r.status_code == 401

    # 5th attempt from same account & IP is throttled (429 with Retry-After)
    throttled = client.post(
        "/auth/login",
        json={"email": "victim@example.com", "password": "correctpassword123"},
        headers={"X-Forwarded-For": "1.1.1.1"},
    )
    assert throttled.status_code == 429
    assert int(throttled.headers["Retry-After"]) >= 1

    # Account-level throttle also blocks same account from a different IP
    throttled_other_ip = client.post(
        "/auth/login",
        json={"email": "victim@example.com", "password": "correctpassword123"},
        headers={"X-Forwarded-For": "2.2.2.2"},
    )
    assert throttled_other_ip.status_code == 429

    # IP-level throttle blocks a different account from the throttled IP 1.1.1.1
    throttled_other_account = client.post(
        "/auth/login",
        json={"email": "other@example.com", "password": "anypassword123"},
        headers={"X-Forwarded-For": "1.1.1.1"},
    )
    assert throttled_other_account.status_code == 429


def test_csrf_rejection_and_logout_revokes_session(
    auth_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, _ = auth_client
    signup_resp = client.post(
        "/auth/signup",
        json={"name": "CSRF User", "email": "csrf@example.com", "password": "strongpassword123"},
    )
    csrf_token = signup_resp.json()["csrf_token"]

    # Missing CSRF header -> 403
    assert client.post("/auth/logout").status_code == 403
    # Wrong CSRF header -> 403
    assert client.post("/auth/logout", headers={"X-CSRF-Token": "wrong"}).status_code == 403
    # Valid CSRF header -> 204 and /me is now 401
    assert client.post("/auth/logout", headers={"X-CSRF-Token": csrf_token}).status_code == 204
    assert client.get("/me").status_code == 401


def test_expired_session_returns_401(
    auth_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    import asyncio

    client, session_factory = auth_client
    client.post(
        "/auth/signup",
        json={"name": "Expire", "email": "expire@example.com", "password": "strongpassword123"},
    )

    async def expire_sessions() -> None:
        async with session_factory() as db:
            rows = (await db.execute(select(Session))).scalars().all()
            for row in rows:
                row.expires_at = datetime.now(UTC) - timedelta(minutes=5)
            await db.commit()

    asyncio.run(expire_sessions())
    assert client.get("/me").status_code == 401


def test_google_oidc_happy_path_and_no_silent_merge(
    auth_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    import asyncio
    from urllib.parse import parse_qs, urlparse

    client, session_factory = auth_client

    # 1. Happy path new Google user
    app.dependency_overrides[get_oidc_client] = lambda: FakeOIDCClient()
    login_resp = client.get("/auth/google/login", follow_redirects=False)
    assert login_resp.status_code == 302
    state = parse_qs(urlparse(login_resp.headers["location"]).query)["state"][0]

    cb_resp = client.get(
        f"/auth/google/callback?code=fake-code&state={state}",
        follow_redirects=False,
    )
    assert cb_resp.status_code == 302
    assert cb_resp.headers["location"].endswith("/app")

    me_resp = client.get("/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "googleuser@example.com"
    assert me_resp.json()["has_google"] is True
    assert me_resp.json()["has_password"] is False

    # 2. Existing password user: Google login with same email must NOT silently merge
    client.cookies.clear()
    client.post(
        "/auth/signup",
        json={"name": "Pass User", "email": "existing@example.com", "password": "strongpassword123"},
    )
    client.cookies.clear()

    app.dependency_overrides[get_oidc_client] = lambda: FakeOIDCClient(
        GoogleUserInfo(
            sub="google-sub-999",
            email="existing@example.com",
            email_verified=True,
            name="Existing",
        )
    )
    login_resp2 = client.get("/auth/google/login", follow_redirects=False)
    state2 = parse_qs(urlparse(login_resp2.headers["location"]).query)["state"][0]
    cb_resp2 = client.get(
        f"/auth/google/callback?code=fake-code&state={state2}",
        follow_redirects=False,
    )
    assert cb_resp2.status_code == 302
    assert "error=account_exists_password" in cb_resp2.headers["location"]
    assert client.get("/me").status_code == 401

    async def check_not_merged() -> None:
        async with session_factory() as db:
            u = (await db.execute(select(User).where(User.email == "existing@example.com"))).scalar_one()
            assert u.google_sub is None

    asyncio.run(check_not_merged())
