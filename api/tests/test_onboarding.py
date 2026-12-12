"""Tests for M2 onboarding: alias normalization, taxonomy validation, and preferences API."""

from collections.abc import AsyncGenerator, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.onboarding.vocabulary import normalize_skill, normalize_skills


@pytest.fixture()
def onboarding_client() -> Iterator[TestClient]:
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
        yield client
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


def test_skill_alias_normalization_unit() -> None:
    assert normalize_skill("js") == "JavaScript"
    assert normalize_skill("TS") == "TypeScript"
    assert normalize_skill("k8s") == "Kubernetes"
    assert normalize_skill("postgres") == "PostgreSQL"
    assert normalize_skill("  MyCustomSkill  ") == "MyCustomSkill"

    deduped = normalize_skills(["JS", "JavaScript", "py", "Python", "Zig", "zig"])
    assert deduped == ["JavaScript", "Python", "Zig"]


def test_metadata_endpoint(onboarding_client: TestClient) -> None:
    resp = onboarding_client.get("/onboarding/metadata")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["skills"]) >= 300
    assert "Software Engineering" in data["roles"]
    assert "Bengaluru" in data["locations"]


def test_preferences_lifecycle_and_validation(onboarding_client: TestClient) -> None:
    # Unauthenticated -> 401
    assert onboarding_client.get("/onboarding/preferences").status_code == 401

    signup = onboarding_client.post(
        "/auth/signup",
        json={"name": "Saachi", "email": "onboard@example.com", "password": "strongpassword123"},
    )
    csrf = signup.json()["csrf_token"]

    me_before = onboarding_client.get("/me").json()
    assert me_before["onboarding_completed"] is False

    # Missing CSRF -> 403
    no_csrf = onboarding_client.put(
        "/onboarding/preferences",
        json={"skills": ["js"], "roles": ["Backend"], "locations": ["Mumbai"]},
    )
    assert no_csrf.status_code == 403

    # Unknown role -> 422
    bad_role = onboarding_client.put(
        "/onboarding/preferences",
        headers={"X-CSRF-Token": csrf},
        json={"skills": ["js"], "roles": ["Astronaut"], "locations": ["Mumbai"]},
    )
    assert bad_role.status_code == 422

    # Empty locations and open_to_remote=False -> 422
    bad_loc = onboarding_client.put(
        "/onboarding/preferences",
        headers={"X-CSRF-Token": csrf},
        json={
            "skills": ["js"],
            "roles": ["Backend"],
            "locations": [],
            "open_to_remote": False,
        },
    )
    assert bad_loc.status_code == 422

    # Valid save with alias normalization & custom skill
    saved = onboarding_client.put(
        "/onboarding/preferences",
        headers={"X-CSRF-Token": csrf},
        json={
            "skills": ["JS", "py", "CustomTool"],
            "roles": ["Backend", "Full-Stack"],
            "locations": ["Mumbai", "Bengaluru"],
            "open_to_remote": True,
            "open_to_relocate": True,
            "min_stipend_inr_month": 20000,
            "include_undisclosed_stipend": False,
            "graduation_year": 2027,
        },
    )
    assert saved.status_code == 200
    body = saved.json()
    assert body["skills"] == ["JavaScript", "Python", "CustomTool"]
    assert body["roles"] == ["Backend", "Full-Stack"]
    assert body["min_stipend_inr_month"] == 20000
    assert body["onboarding_completed"] is True

    me_after = onboarding_client.get("/me").json()
    assert me_after["onboarding_completed"] is True

    # Edit later via PUT
    updated = onboarding_client.put(
        "/onboarding/preferences",
        headers={"X-CSRF-Token": csrf},
        json={
            "skills": ["ts"],
            "roles": ["Frontend"],
            "locations": [],
            "open_to_remote": True,
            "open_to_relocate": False,
            "min_stipend_inr_month": 15000,
            "include_undisclosed_stipend": True,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["skills"] == ["TypeScript"]
