"""M5 hybrid matching and per-user internship actions."""

import asyncio
from collections.abc import AsyncGenerator, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.internships.models import Internship
from app.main import app
from app.matching.scoring import MatchScore, score_internships
from app.onboarding.models import UserPreferences


def _posting(
    *,
    posting_id: str,
    location: str = "Bengaluru, India",
    skills: list[str] | None = None,
    stipend: int | None = 25000,
    disclosed: bool = True,
    remote: bool = False,
) -> Internship:
    return Internship(
        id=posting_id,
        source="greenhouse",
        source_id=posting_id,
        company="Example",
        title="Software Engineering Intern",
        location=location,
        description="Build backend services and APIs.",
        skills=skills or [],
        requirements=[],
        stipend_inr_month=stipend,
        stipend_disclosed=disclosed,
        remote=remote,
        duration=None,
        deadline=None,
        url=f"https://example.test/jobs/{posting_id}",
        published_at=None,
        is_internship=True,
        dedupe_hash=posting_id.ljust(64, "0"),
    )


def _preferences() -> UserPreferences:
    return UserPreferences(
        user_id="test-user",
        skills=["Python"],
        roles=["Backend"],
        locations=["Bengaluru"],
        open_to_remote=True,
        open_to_relocate=False,
        min_stipend_inr_month=20000,
        include_undisclosed_stipend=False,
        onboarding_completed=True,
    )


def test_hard_filters_and_missing_skills_do_not_disqualify() -> None:
    accepted = _posting(posting_id="accepted", skills=[])
    postings = [
        accepted,
        _posting(posting_id="low-stipend", stipend=10000, skills=["Python"]),
        _posting(posting_id="wrong-city", location="Chennai", skills=["Python"]),
        _posting(
            posting_id="undisclosed",
            stipend=None,
            disclosed=False,
            skills=["Python"],
        ),
    ]

    def fake_embedder(texts: list[str]) -> list[list[float]]:
        assert len(texts) == 2
        return [[1.0, 0.0], [0.8, 0.6]]

    matches = score_internships(
        postings, _preferences(), embedder=fake_embedder, strict_preferences=True
    )
    assert [match.internship.id for match in matches] == ["accepted"]
    assert matches[0].score > 0
    assert matches[0].skill_overlap == 0
    assert matches[0].embedding_similarity == 0.8
    assert any("not treated as a disqualifier" in reason for reason in matches[0].reasons)


def test_configured_weights_change_skill_and_embedding_contributions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with_skill = _posting(posting_id="with-skill", skills=["Python"])
    without_skill = _posting(posting_id="without-skill", skills=[])
    monkeypatch.setattr("app.matching.scoring.settings.matching_skill_weight", 1.0)
    monkeypatch.setattr("app.matching.scoring.settings.matching_embedding_weight", 0.0)

    def fake_embedder(texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0], [0.0, 1.0], [1.0, 0.0]]

    matches = score_internships(
        [with_skill, without_skill],
        _preferences(),
        embedder=fake_embedder,
    )
    assert [(match.internship.id, match.score) for match in matches] == [
        ("with-skill", 100.0),
        ("without-skill", 0.0),
    ]


@pytest.fixture()
def matching_client() -> Iterator[tuple[TestClient, async_sessionmaker[AsyncSession]]]:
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


def test_feed_actions_are_user_scoped_and_filterable(
    matching_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session_factory = matching_client
    signup = client.post(
        "/auth/signup",
        json={
            "name": "Test User",
            "email": "matching@example.com",
            "password": "strongpassword123",
        },
    )
    assert signup.status_code == 201
    csrf = signup.json()["csrf_token"]
    user_id = client.get("/me").json()["id"]
    prefs_response = client.put(
        "/onboarding/preferences",
        headers={"X-CSRF-Token": csrf},
        json={
            "skills": ["Python"],
            "roles": ["Backend"],
            "locations": ["Bengaluru"],
            "open_to_remote": True,
            "open_to_relocate": False,
            "min_stipend_inr_month": 0,
            "include_undisclosed_stipend": True,
        },
    )
    assert prefs_response.status_code == 200

    async def add_posting() -> None:
        async with session_factory() as db:
            db.add(_posting(posting_id="feed-post", skills=["Python"]))
            await db.commit()

    asyncio.run(add_posting())

    allowed_user_ids = {user_id}

    def fake_scoring(
        postings: list[Internship],
        preferences: UserPreferences,
    ) -> list[MatchScore]:
        assert preferences.user_id in allowed_user_ids
        return [
            MatchScore(
                internship=posting,
                score=87.5,
                skill_overlap=1.0,
                embedding_similarity=0.75,
                matched_skills=["Python"],
                reasons=["Python matches your preferences."],
            )
            for posting in postings
        ]

    monkeypatch.setattr("app.internships.router.score_internships", fake_scoring)
    first_feed = client.get("/internships")
    assert first_feed.status_code == 200
    assert first_feed.json()[0]["match_score"] == 87.5
    assert first_feed.json()[0]["match_reasons"] == ["Python matches your preferences."]

    action_url = "/internships/feed-post/actions"
    assert client.patch(action_url, json={"saved": True}).status_code == 403
    assert (
        client.patch(
            action_url,
            headers={"X-CSRF-Token": csrf},
            json={},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            action_url,
            headers={"X-CSRF-Token": csrf},
            json={"saved": None},
        ).status_code
        == 422
    )
    saved = client.patch(
        action_url,
        headers={"X-CSRF-Token": csrf},
        json={"saved": True, "feedback": "relevant"},
    )
    assert saved.status_code == 200
    assert saved.json()["saved"] is True
    assert client.get("/internships?saved_only=true").json()[0]["saved"] is True

    hidden = client.patch(
        action_url,
        headers={"X-CSRF-Token": csrf},
        json={"hidden": True},
    )
    assert hidden.status_code == 200
    assert client.get("/internships").json() == []
    hidden_feed = client.get("/internships?include_hidden=true").json()
    assert hidden_feed[0]["hidden"] is True
    assert hidden_feed[0]["feedback"] == "relevant"
    cleared_feedback = client.patch(
        action_url,
        headers={"X-CSRF-Token": csrf},
        json={"feedback": None},
    )
    assert cleared_feedback.status_code == 200
    assert cleared_feedback.json()["feedback"] is None
    assert (
        client.patch(
            "/internships/not-a-posting/actions",
            headers={"X-CSRF-Token": csrf},
            json={"saved": True},
        ).status_code
        == 404
    )

    other_signup = client.post(
        "/auth/signup",
        json={
            "name": "Other User",
            "email": "other-matching@example.com",
            "password": "strongpassword123",
        },
    )
    assert other_signup.status_code == 201
    other_csrf = other_signup.json()["csrf_token"]
    other_id = client.get("/me").json()["id"]
    allowed_user_ids.add(other_id)
    other_preferences = client.put(
        "/onboarding/preferences",
        headers={"X-CSRF-Token": other_csrf},
        json={
            "skills": ["Python"],
            "roles": ["Backend"],
            "locations": ["Bengaluru"],
            "open_to_remote": True,
            "open_to_relocate": False,
            "min_stipend_inr_month": 0,
            "include_undisclosed_stipend": True,
        },
    )
    assert other_preferences.status_code == 200
    other_feed = client.get("/internships")
    assert other_feed.status_code == 200
    assert other_feed.json()[0]["saved"] is False
    assert other_feed.json()[0]["hidden"] is False
    assert client.get("/internships?saved_only=true").json() == []


def test_feed_requires_completed_onboarding(
    matching_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, _session_factory = matching_client
    signup = client.post(
        "/auth/signup",
        json={
            "name": "New User",
            "email": "new-matching@example.com",
            "password": "strongpassword123",
        },
    )
    assert signup.status_code == 201
    response = client.get("/internships")
    assert response.status_code == 409
    assert "Complete onboarding" in response.json()["detail"]


def test_preferences_rank_without_hiding_other_cities_or_unknown_stipends() -> None:
    preferences = _preferences()
    preferences.roles = ["Product Management"]
    preferences.locations = ["Mumbai"]
    preferences.min_stipend_inr_month = 15000
    preferred = _posting(posting_id="mumbai", location="Mumbai", skills=["Python"])
    other = _posting(
        posting_id="other", location="Delhi", stipend=None, disclosed=False, skills=["Python"]
    )
    matches = score_internships(
        [other, preferred],
        preferences,
        embedder=lambda texts: [[1.0, 0.0] for _ in texts],
    )
    assert [m.internship.id for m in matches] == ["mumbai", "other"]
    assert matches[0].matches_preferences is True
    assert matches[1].matches_preferences is False
    assert matches[0].score > matches[1].score
    assert (
        len(
            score_internships(
                [other],
                preferences,
                embedder=lambda texts: [[1.0, 0.0] for _ in texts],
                strict_preferences=True,
            )
        )
        == 0
    )


def test_ranking_without_the_embedding_model_for_small_hosts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """MATCHING_EMBEDDING_WEIGHT=0 must never load the model and still rank by skills."""
    monkeypatch.setattr(settings, "matching_embedding_weight", 0.0)
    monkeypatch.setattr(settings, "matching_skill_weight", 1.0)

    def forbidden(texts: list[str]) -> list[list[float]]:
        raise AssertionError("the embedding model must not be used")

    prefs = UserPreferences(
        user_id="u",
        skills=["Python"],
        roles=[],
        locations=[],
        open_to_remote=True,
        open_to_relocate=True,
        min_stipend_inr_month=0,
        include_undisclosed_stipend=True,
    )

    def make(post_id: str, skills: list[str]) -> Internship:
        return Internship(
            id=post_id,
            source="x",
            source_id=post_id,
            company="C",
            title="Intern",
            location="Pune",
            description="d",
            skills=skills,
            requirements=[],
            stipend_disclosed=False,
            remote=False,
            url="u",
            is_internship=True,
            dedupe_hash=post_id * 64,
        )

    ranked = score_internships([make("a", ["Go"]), make("b", ["Python"])], prefs, forbidden)
    assert [m.internship.id for m in ranked] == ["b", "a"]
