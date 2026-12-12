"""Account export and deletion, production settings, metrics and the upload limit."""

import asyncio
from collections.abc import AsyncGenerator, Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.models import User
from app.core import metrics
from app.core.config import Settings, settings
from app.db.base import Base
from app.db.session import get_db
from app.fit.ratelimit import reset_rate_limits
from app.llm.client import RulesOnlyLLMClient, get_llm_client
from app.main import app
from app.resumes.models import EvidenceItem, Resume
from app.tracker.models import TrackerCard

Factory = async_sessionmaker[AsyncSession]


@pytest.fixture()
def env() -> Iterator[tuple[TestClient, Factory]]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def init() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(init())

    async def override_db() -> AsyncGenerator[AsyncSession, None]:
        async with factory() as session:
            yield session

    reset_rate_limits()
    metrics.reset()
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_llm_client] = lambda: RulesOnlyLLMClient()
    try:
        yield TestClient(app), factory
    finally:
        app.dependency_overrides.clear()
        reset_rate_limits()
        asyncio.run(engine.dispose())


def signup(client: TestClient, email: str) -> tuple[str, str]:
    body = client.post(
        "/auth/signup", json={"name": "Jordan Lee", "email": email, "password": "strongpassword123"}
    ).json()
    return body["csrf_token"], body["user"]["id"]


def seed(factory: Factory, user_id: str) -> None:
    async def run() -> None:
        async with factory() as db:
            db.add(
                Resume(
                    id=f"r-{user_id}",
                    user_id=user_id,
                    label="Mine",
                    raw_text="secret text",
                    parsed={"skills": ["Python"]},
                    status="ready",
                )
            )
            await db.flush()
            db.add(
                EvidenceItem(
                    user_id=user_id,
                    resume_id=f"r-{user_id}",
                    kind="project",
                    title="P",
                    text="Built a thing.",
                )
            )
            db.add(
                TrackerCard(
                    user_id=user_id,
                    title="Intern",
                    company="Acme",
                    location="Pune",
                    status="Saved",
                    position=0,
                )
            )
            await db.commit()

    asyncio.run(run())


def count(
    factory: Factory, model: type[Resume] | type[EvidenceItem] | type[TrackerCard], user_id: str
) -> int:
    async def run() -> int:
        async with factory() as db:
            rows = (await db.execute(select(model).where(model.user_id == user_id))).scalars().all()
            return len(rows)

    return asyncio.run(run())


def test_export_contains_only_my_data_and_no_credentials(env: tuple[TestClient, Factory]) -> None:
    client, factory = env
    _, mine = signup(client, "me@example.com")
    seed(factory, mine)
    other = TestClient(app)
    _, theirs = signup(other, "them@example.com")
    seed(factory, theirs)

    response = client.get("/account/export")
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    body = response.json()
    assert body["account"]["email"] == "me@example.com"
    assert [r["label"] for r in body["resumes"]] == ["Mine"]
    assert [c["company"] for c in body["tracker_cards"]] == ["Acme"]
    text = response.text
    assert "password_hash" not in text and "csrf_token" not in text and "google_sub" not in text
    assert theirs not in text and "them@example.com" not in text
    assert TestClient(app).get("/account/export").status_code == 401


def test_delete_needs_csrf_and_confirmation_then_removes_everything(
    env: tuple[TestClient, Factory],
) -> None:
    client, factory = env
    csrf, mine = signup(client, "me@example.com")
    seed(factory, mine)
    other = TestClient(app)
    _, theirs = signup(other, "them@example.com")
    seed(factory, theirs)

    assert client.request("DELETE", "/account", json={"confirm": "DELETE"}).status_code == 403
    headers = {"X-CSRF-Token": csrf}
    assert (
        client.request("DELETE", "/account", headers=headers, json={"confirm": "no"}).status_code
        == 422
    )
    assert count(factory, Resume, mine) == 1  # nothing happened yet

    assert (
        client.request(
            "DELETE", "/account", headers=headers, json={"confirm": "DELETE"}
        ).status_code
        == 204
    )
    assert count(factory, Resume, mine) == 0
    assert count(factory, EvidenceItem, mine) == 0
    assert count(factory, TrackerCard, mine) == 0

    async def users() -> int:
        async with factory() as db:
            return int(await db.scalar(select(func.count()).select_from(User)) or 0)

    assert asyncio.run(users()) == 1  # only the other account remains
    assert count(factory, Resume, theirs) == 1
    assert client.get("/me").status_code == 401  # the session is gone too


def test_metrics_off_by_default_and_counts_without_personal_data(
    env: tuple[TestClient, Factory], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = env
    signup(client, "me@example.com")
    assert client.get("/metrics").status_code == 404
    monkeypatch.setattr(settings, "metrics_token", "s3cret-token")
    assert client.get("/metrics", headers={"X-Metrics-Token": "wrong"}).status_code == 404
    counts = client.get("/metrics", headers={"X-Metrics-Token": "s3cret-token"}).json()
    assert counts["POST /auth/signup 2xx"] == 1
    assert "me@example.com" not in str(counts)


def test_upload_is_rate_limited(
    env: tuple[TestClient, Factory], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = env
    csrf, _ = signup(client, "me@example.com")
    monkeypatch.setattr(settings, "upload_per_minute", 2)
    codes = [
        client.post(
            "/resumes/upload",
            headers={"X-CSRF-Token": csrf},
            files={"file": ("a.txt", b"x", "text/plain")},
        ).status_code
        for _ in range(3)
    ]
    assert codes[:2] == [400, 400] and codes[2] == 429


_GOOD = {
    "api_env": "production",
    "secret_key": "x" * 40,
    "cookie_secure": True,
    "cors_origins": "https://app.example.org",
    "frontend_url": "https://app.example.org",
    "trusted_proxy_hops": 1,
}


def build(values: dict[str, object]) -> Settings:
    """Build Settings from explicit values only, ignoring any local .env file."""
    return Settings.model_validate(values)


def test_production_settings_accept_a_safe_configuration() -> None:
    assert build(_GOOD).api_env == "production"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("secret_key", "dev-secret-change-in-production"),
        ("secret_key", "short"),
        ("cookie_secure", False),
        ("cors_origins", "http://app.example.org"),
        ("cors_origins", "*"),
        ("frontend_url", "http://localhost:3000"),
        ("trusted_proxy_hops", 0),
    ],
)
def test_production_settings_refuse_unsafe_values(field: str, value: object) -> None:
    with pytest.raises(ValidationError, match="Unsafe production settings"):
        build({**_GOOD, field: value})


def test_development_defaults_still_start() -> None:
    assert build({}).api_env == "development"
