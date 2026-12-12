"""M6 application tracker API and ownership tests."""

import asyncio
from collections.abc import AsyncGenerator, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.session import get_db
from app.internships.models import Internship
from app.main import app
from app.resumes.models import Resume
from app.tracker.statuses import DEFAULT_TRACKER_STATUSES


@pytest.fixture()
def tracker_client() -> Iterator[tuple[TestClient, async_sessionmaker[AsyncSession]]]:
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


def _signup(client: TestClient, email: str) -> tuple[str, str]:
    response = client.post(
        "/auth/signup",
        json={"name": "Tracker Tester", "email": email, "password": "strongpassword123"},
    )
    assert response.status_code == 201
    body = response.json()
    return str(body["csrf_token"]), str(body["user"]["id"])


def _internship() -> Internship:
    return Internship(
        id="tracker-internship",
        source="greenhouse",
        source_id="tracker-source",
        company="Example Co",
        title="Backend Intern",
        location="Bengaluru",
        description="Build backend services.",
        skills=["Python"],
        requirements=["Python"],
        stipend_inr_month=20000,
        stipend_disclosed=True,
        remote=False,
        duration="3 months",
        deadline="2027-01-31",
        url="https://boards.greenhouse.io/example/jobs/1",
        published_at=None,
        is_internship=True,
        dedupe_hash="1" * 64,
    )


def test_tracker_config_and_feed_save_apply_history(
    tracker_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = tracker_client
    csrf, _user_id = _signup(client, "tracker-flow@example.com")

    async def add_internship() -> None:
        async with session_factory() as db:
            db.add(_internship())
            await db.commit()

    asyncio.run(add_internship())

    config = client.get("/tracker/config")
    assert config.status_code == 200
    assert config.json()["statuses"] == list(DEFAULT_TRACKER_STATUSES)

    saved = client.patch(
        "/internships/tracker-internship/actions",
        headers={"X-CSRF-Token": csrf},
        json={"saved": True},
    )
    assert saved.status_code == 200
    cards = client.get("/tracker/cards").json()
    assert len(cards) == 1
    card = cards[0]
    assert card["status"] == "Saved"
    assert card["title"] == "Backend Intern"
    assert card["company"] == "Example Co"
    assert card["location"] == "Bengaluru"
    assert card["deadline"] == "2027-01-31"
    assert card["url"] == "https://boards.greenhouse.io/example/jobs/1"

    applied = client.post(
        "/tracker/from-internship/tracker-internship",
        headers={"X-CSRF-Token": csrf},
        json={"status": "Applied"},
    )
    assert applied.status_code == 201
    assert applied.json()["id"] == card["id"]
    assert applied.json()["status"] == "Applied"
    assert applied.json()["applied_at"] is not None

    history = client.get(f"/tracker/cards/{card['id']}/history")
    assert history.status_code == 200
    assert [(event["from_status"], event["to_status"]) for event in history.json()] == [
        (None, "Saved"),
        ("Saved", "Applied"),
    ]
    summary = client.get("/tracker/summary").json()
    assert summary["counts"]["Applied"] == 1
    assert summary["funnel"][1] == {"stage": "Applied", "count": 1}


def test_tracker_is_user_scoped_including_card_ids_and_resume_references(
    tracker_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = tracker_client
    csrf_a, user_a_id = _signup(client, "tracker-a@example.com")

    async def add_resume_owned_by_a() -> str:
        async with session_factory() as db:
            resume = Resume(
                user_id=user_a_id,
                label="Private resume",
                raw_text="synthetic test text",
                parsed={},
                status="reviewed",
                parse_method="rules",
            )
            db.add(resume)
            await db.commit()
            return resume.id

    resume_a_id = asyncio.run(add_resume_owned_by_a())
    assert client.post(
        "/tracker/cards",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "title": "External role",
            "company": "A Company",
            "location": "Remote",
            "resume_id": resume_a_id,
        },
    ).status_code == 201
    card_a_id = client.get("/tracker/cards").json()[0]["id"]

    csrf_b, _user_b_id = _signup(client, "tracker-b@example.com")
    assert client.get("/tracker/cards").json() == []
    assert client.get(f"/tracker/cards/{card_a_id}/history").status_code == 404
    assert client.patch(
        f"/tracker/cards/{card_a_id}",
        headers={"X-CSRF-Token": csrf_b},
        json={"notes": "attempted cross-account edit"},
    ).status_code == 404
    assert client.post(
        "/tracker/cards",
        headers={"X-CSRF-Token": csrf_b},
        json={
            "title": "External role",
            "company": "B Company",
            "location": "Remote",
            "resume_id": resume_a_id,
        },
    ).status_code == 404


def test_tracker_validates_csrf_fields_transitions_and_persists_order(
    tracker_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, _session_factory = tracker_client
    csrf, _user_id = _signup(client, "tracker-validation@example.com")
    card_body = {
        "title": "External backend role",
        "company": "Another Co",
        "location": "Mumbai",
        "notes": "Remember to tailor the projects section.",
        "url": "https://example.test/jobs/123",
    }

    assert client.post("/tracker/cards", json=card_body).status_code == 403
    first = client.post(
        "/tracker/cards",
        headers={"X-CSRF-Token": csrf},
        json=card_body,
    )
    second = client.post(
        "/tracker/cards",
        headers={"X-CSRF-Token": csrf},
        json={**card_body, "title": "Another external role"},
    )
    assert first.status_code == 201
    assert second.status_code == 201

    first_id = first.json()["id"]
    second_id = second.json()["id"]
    invalid_transition = client.patch(
        f"/tracker/cards/{first_id}",
        headers={"X-CSRF-Token": csrf},
        json={"status": "Offer"},
    )
    assert invalid_transition.status_code == 422
    too_long_notes = client.patch(
        f"/tracker/cards/{first_id}",
        headers={"X-CSRF-Token": csrf},
        json={"notes": "x" * 4001},
    )
    assert too_long_notes.status_code == 422
    unsafe_link = client.post(
        "/tracker/cards",
        headers={"X-CSRF-Token": csrf},
        json={**card_body, "url": "javascript:alert(1)"},
    )
    assert unsafe_link.status_code == 422

    reordered = client.patch(
        f"/tracker/cards/{second_id}",
        headers={"X-CSRF-Token": csrf},
        json={"position": 0},
    )
    assert reordered.status_code == 200
    after_refresh = client.get("/tracker/cards").json()
    assert [card["id"] for card in after_refresh] == [second_id, first_id]

    moved = client.patch(
        f"/tracker/cards/{second_id}",
        headers={"X-CSRF-Token": csrf},
        json={"status": "Applied", "position": 0},
    )
    assert moved.status_code == 200
    assert moved.json()["status"] == "Applied"
    assert client.get(f"/tracker/cards/{second_id}/history").json()[-1]["to_status"] == "Applied"
    final_cards = client.get("/tracker/cards").json()
    assert [(card["status"], card["position"]) for card in final_cards] == [
        ("Saved", 0),
        ("Applied", 0),
    ]


def test_tracker_column_order_is_configurable(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import Settings

    reordered_statuses = list(reversed(DEFAULT_TRACKER_STATUSES))
    configured = Settings(tracker_statuses=reordered_statuses)
    assert configured.tracker_statuses == reordered_statuses
    monkeypatch.setenv("TRACKER_STATUSES", '["Saved","Saved"]')
    with pytest.raises(ValueError, match="each column once"):
        Settings()
