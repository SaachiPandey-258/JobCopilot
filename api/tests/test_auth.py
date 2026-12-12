"""Tests for M1 authentication: signup, login, sessions, CSRF, throttling, and Google OIDC."""

from collections.abc import AsyncGenerator, Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException, status
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.models import Session, User
from app.auth.oidc import GoogleUserInfo, OIDCClient, build_pkce_challenge, get_oidc_client
from app.auth.security import SESSION_COOKIE_NAME, hash_session_id, unsign_session_id
from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app


class FakeOIDCClient(OIDCClient):
    """Deterministic fake Google OIDC client validating PKCE and nonce."""

    def __init__(
        self,
        info: GoogleUserInfo | None = None,
        *,
        override_nonce: str | None = None,
    ) -> None:
        self._info = info or GoogleUserInfo(
            sub="google-sub-123",
            email="googleuser@example.com",
            email_verified=True,
            name="Google User",
        )
        self._override_nonce = override_nonce
        self.last_code_challenge: str | None = None
        self.last_code_verifier: str | None = None

    def is_configured(self) -> bool:
        return True

    def get_authorization_url(self, state: str, nonce: str, code_challenge: str) -> str:
        self.last_code_challenge = code_challenge
        return (
            "https://accounts.google.com/o/oauth2/v2/auth"
            f"?state={state}&nonce={nonce}&code_challenge={code_challenge}"
        )

    async def exchange_code(
        self, code: str, *, code_verifier: str, expected_nonce: str
    ) -> GoogleUserInfo:
        self.last_code_verifier = code_verifier
        if self.last_code_challenge is not None:
            assert build_pkce_challenge(code_verifier) == self.last_code_challenge
        actual_nonce = self._override_nonce if self._override_nonce is not None else expected_nonce
        if actual_nonce != expected_nonce:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="OIDC nonce mismatch",
            )
        return self._info


@pytest.fixture()
def auth_client() -> Iterator[tuple[TestClient, async_sessionmaker[AsyncSession]]]:
    """Provide a TestClient backed by an isolated in-memory SQLite async DB."""
    import asyncio

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def init_models() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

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
    import asyncio

    client, session_factory = auth_client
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
    assert "samesite=lax" in session_cookie_header.lower()
    assert "HttpOnly" not in csrf_cookie_header

    # Confirm session ID is hashed at rest (raw token != DB id, sha256(raw_token) == DB id)
    raw_cookie = client.cookies.get(SESSION_COOKIE_NAME)
    assert raw_cookie is not None
    raw_token = unsign_session_id(raw_cookie)
    assert raw_token is not None

    async def verify_hashed_at_rest() -> None:
        async with session_factory() as db:
            rows = (await db.execute(select(Session))).scalars().all()
            assert len(rows) == 1
            assert rows[0].id != raw_token
            assert rows[0].id == hash_session_id(raw_token)

    asyncio.run(verify_hashed_at_rest())

    me_resp = client.get("/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "saachi@example.com"


def test_session_rotated_on_login(
    auth_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    import asyncio

    client, session_factory = auth_client
    client.post(
        "/auth/signup",
        json={"name": "Rotate", "email": "rotate@example.com", "password": "strongpassword123"},
    )
    first_cookie = client.cookies.get(SESSION_COOKIE_NAME)
    assert first_cookie is not None
    first_hash = hash_session_id(unsign_session_id(first_cookie) or "")

    login_resp = client.post(
        "/auth/login",
        json={"email": "rotate@example.com", "password": "strongpassword123"},
    )
    assert login_resp.status_code == 200
    second_cookie = client.cookies.get(SESSION_COOKIE_NAME)
    assert second_cookie is not None
    second_hash = hash_session_id(unsign_session_id(second_cookie) or "")
    assert second_hash != first_hash

    async def check_old_revoked() -> None:
        async with session_factory() as db:
            old_sess = (
                await db.execute(select(Session).where(Session.id == first_hash))
            ).scalar_one()
            new_sess = (
                await db.execute(select(Session).where(Session.id == second_hash))
            ).scalar_one()
            assert old_sess.revoked_at is not None
            assert new_sess.revoked_at is None

    asyncio.run(check_old_revoked())


def test_cookie_secure_flag_env_configurable(
    auth_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = auth_client
    monkeypatch.setattr(settings, "cookie_secure", True)
    resp = client.post(
        "/auth/signup",
        json={
            "name": "Secure User",
            "email": "secure@example.com",
            "password": "strongpassword123",
        },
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


def test_login_identical_error_and_timing_equalization_for_unknown_email(
    auth_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = auth_client
    client.post(
        "/auth/signup",
        json={"name": "Known", "email": "known@example.com", "password": "correctpassword123"},
    )

    verify_calls = 0
    from app.auth import router as auth_router

    orig_verify = auth_router.verify_password

    def counting_verify(pw: str, pw_hash: str) -> bool:
        nonlocal verify_calls
        verify_calls += 1
        return orig_verify(pw, pw_hash)

    monkeypatch.setattr(auth_router, "verify_password", counting_verify)

    wrong_pw = client.post(
        "/auth/login",
        json={"email": "known@example.com", "password": "wrongpassword"},
    )
    unknown_email = client.post(
        "/auth/login",
        json={"email": "unknown@example.com", "password": "wrongpassword"},
    )
    assert wrong_pw.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_pw.json() == unknown_email.json()
    assert verify_calls == 2


def test_progressive_throttling_email_ip_and_separate_ip_and_trusted_hops(
    auth_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = auth_client
    monkeypatch.setattr(settings, "trusted_proxy_hops", 1)

    client.post(
        "/auth/signup",
        json={"name": "User", "email": "victim@example.com", "password": "correctpassword123"},
    )

    # 4 wrong attempts from 1.1.1.1 -> 4th sets 5s cooldown on (victim, 1.1.1.1) and 1.1.1.1
    for _ in range(4):
        r = client.post(
            "/auth/login",
            json={"email": "victim@example.com", "password": "wrong"},
            headers={"X-Forwarded-For": "9.9.9.9, 1.1.1.1"},
        )
        assert r.status_code == 401

    # 5th attempt from same email+IP is throttled (429)
    throttled = client.post(
        "/auth/login",
        json={"email": "victim@example.com", "password": "correctpassword123"},
        headers={"X-Forwarded-For": "1.1.1.1"},
    )
    assert throttled.status_code == 429
    assert int(throttled.headers["Retry-After"]) >= 1

    # Different IP (2.2.2.2) can still log into victim@example.com (email+IP isolation)
    ok_other_ip = client.post(
        "/auth/login",
        json={"email": "victim@example.com", "password": "correctpassword123"},
        headers={"X-Forwarded-For": "2.2.2.2"},
    )
    assert ok_other_ip.status_code == 200

    # Separate per-IP limit still blocks another account from throttled IP 1.1.1.1
    throttled_ip = client.post(
        "/auth/login",
        json={"email": "other@example.com", "password": "anypassword123"},
        headers={"X-Forwarded-For": "1.1.1.1"},
    )
    assert throttled_ip.status_code == 429


def test_trusted_proxy_hops_zero_ignores_xff(
    auth_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = auth_client
    monkeypatch.setattr(settings, "trusted_proxy_hops", 0)
    client.post(
        "/auth/signup",
        json={"name": "User", "email": "xff@example.com", "password": "correctpassword123"},
    )
    # Rotating spoofed X-Forwarded-For headers must not bypass throttling when hops=0
    for i in range(4):
        r = client.post(
            "/auth/login",
            json={"email": "xff@example.com", "password": "wrong"},
            headers={"X-Forwarded-For": f"10.0.0.{i}"},
        )
        assert r.status_code == 401

    blocked = client.post(
        "/auth/login",
        json={"email": "xff@example.com", "password": "correctpassword123"},
        headers={"X-Forwarded-For": "10.0.0.99"},
    )
    assert blocked.status_code == 429


def test_csrf_rejection_and_logout_revokes_session(
    auth_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, _ = auth_client
    signup_resp = client.post(
        "/auth/signup",
        json={"name": "CSRF User", "email": "csrf@example.com", "password": "strongpassword123"},
    )
    csrf_token = signup_resp.json()["csrf_token"]

    assert client.post("/auth/logout").status_code == 403
    assert client.post("/auth/logout", headers={"X-CSRF-Token": "wrong"}).status_code == 403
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


def test_google_oidc_pkce_state_nonce_and_no_silent_merge(
    auth_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    import asyncio
    from urllib.parse import parse_qs, urlparse

    client, session_factory = auth_client

    # 1. Happy path with PKCE + state + nonce
    fake_oidc = FakeOIDCClient()
    app.dependency_overrides[get_oidc_client] = lambda: fake_oidc
    login_resp = client.get("/auth/google/login", follow_redirects=False)
    assert login_resp.status_code == 302
    query = parse_qs(urlparse(login_resp.headers["location"]).query)
    state = query["state"][0]
    assert "code_challenge" in query

    cb_resp = client.get(
        f"/auth/google/callback?code=fake-code&state={state}",
        follow_redirects=False,
    )
    assert cb_resp.status_code == 302
    assert cb_resp.headers["location"].endswith("/app")
    assert fake_oidc.last_code_verifier is not None

    me_resp = client.get("/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "googleuser@example.com"
    assert me_resp.json()["has_google"] is True
    assert me_resp.json()["has_password"] is False

    # 2. Nonce mismatch rejected
    client.cookies.clear()
    app.dependency_overrides[get_oidc_client] = lambda: FakeOIDCClient(override_nonce="bad-nonce")
    login_nonce = client.get("/auth/google/login", follow_redirects=False)
    state_nonce = parse_qs(urlparse(login_nonce.headers["location"]).query)["state"][0]
    bad_nonce_resp = client.get(
        f"/auth/google/callback?code=fake-code&state={state_nonce}",
        follow_redirects=False,
    )
    assert bad_nonce_resp.status_code == 400

    # 3. State mismatch rejected
    bad_state_resp = client.get(
        "/auth/google/callback?code=fake-code&state=tampered-state",
        follow_redirects=False,
    )
    assert bad_state_resp.status_code == 400

    # 4. Existing password user: Google login with same email must NOT silently merge
    client.cookies.clear()
    client.post(
        "/auth/signup",
        json={
            "name": "Pass User",
            "email": "existing@example.com",
            "password": "strongpassword123",
        },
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
            u = (
                await db.execute(select(User).where(User.email == "existing@example.com"))
            ).scalar_one()
            assert u.google_sub is None

    asyncio.run(check_not_merged())
