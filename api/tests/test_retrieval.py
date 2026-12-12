"""Tests for section chunking, ranking, citations, and user isolation."""

import asyncio
from collections.abc import AsyncGenerator, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.session import get_db
from app.internships.models import Internship
from app.main import app
from app.resumes.models import EvidenceItem, Resume
from app.retrieval.chunking import chunk_posting
from app.retrieval.models import RetrievalChunk
from app.retrieval.service import RankedChunk, reciprocal_rank_fusion


@pytest.fixture()
def retrieval_client(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, async_sessionmaker[AsyncSession]]]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def init_models() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(init_models())

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as db_session:
            yield db_session

    def fake_embeddings(texts: list[str]) -> list[list[float]]:
        return [[1.0, *([0.0] * 383)] for _ in texts]

    from app.retrieval import service

    monkeypatch.setattr(service, "embed_texts", fake_embeddings)
    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app), session_factory
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


def test_posting_chunks_retain_section_labels() -> None:
    posting = Internship(
        source="greenhouse",
        source_id="501",
        company="Example",
        title="Backend Intern",
        location="Bengaluru",
        description="Build dependable Python services.",
        skills=["Python"],
        requirements=["Experience building APIs"],
        stipend_disclosed=False,
        remote=False,
        url="https://example.test/jobs/501",
        is_internship=True,
        dedupe_hash="x" * 64,
    )
    chunks = chunk_posting(posting)
    assert [chunk.section_label for chunk in chunks] == [
        "Role",
        "Requirement",
        "Skill",
        "Job description",
    ]


def test_reciprocal_rank_fusion_combines_ranked_evidence() -> None:
    first = RetrievalChunk(
        id="first",
        source_type="resume",
        user_id="user-1",
        resume_id="resume-1",
        evidence_item_id="evidence-1",
        section_label="Project: API",
        chunk_index=0,
        text="Built Python APIs",
        content_hash="a" * 64,
        embedding=[1.0] + [0.0] * 383,
    )
    second = RetrievalChunk(
        id="second",
        source_type="resume",
        user_id="user-1",
        resume_id="resume-1",
        evidence_item_id="evidence-2",
        section_label="Experience: Platform",
        chunk_index=0,
        text="Automated service deployment",
        content_hash="b" * 64,
        embedding=[0.0, 1.0] + [0.0] * 382,
    )
    fused = reciprocal_rank_fusion(
        [
            [RankedChunk(first, 1.0), RankedChunk(second, 0.4)],
            [RankedChunk(second, 0.9), RankedChunk(first, 0.2)],
        ],
        limit=2,
    )
    assert {item.chunk.id for item in fused} == {"first", "second"}
    assert fused[0].score == pytest.approx(fused[1].score)


def test_evidence_api_requires_csrf_and_scopes_resume_chunks_to_user(
    retrieval_client: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = retrieval_client
    signup = client.post(
        "/auth/signup",
        json={
            "name": "User One",
            "email": "retrieval@example.com",
            "password": "strongpassword123",
        },
    )
    assert signup.status_code == 201
    user_id = signup.json()["user"]["id"]
    csrf = signup.json()["csrf_token"]
    other_user_id = "00000000-0000-0000-0000-000000000002"
    posting_id = "00000000-0000-0000-0000-000000000003"
    resume_id = "00000000-0000-0000-0000-000000000004"
    other_resume_id = "00000000-0000-0000-0000-000000000005"

    async def seed() -> None:
        async with session_factory() as db:
            db.add_all(
                [
                    Internship(
                        id=posting_id,
                        source="greenhouse",
                        source_id="501",
                        company="Example",
                        title="Backend Intern",
                        location="Bengaluru",
                        description="Build production Python services.",
                        skills=["Python"],
                        requirements=["Python service development"],
                        stipend_disclosed=False,
                        remote=False,
                        url="https://example.test/jobs/501",
                        is_internship=True,
                        dedupe_hash="p" * 64,
                    ),
                    Resume(
                        id=resume_id,
                        user_id=user_id,
                        label="My resume",
                        raw_text="private resume text",
                        parsed={},
                        status="reviewed",
                    ),
                    Resume(
                        id=other_resume_id,
                        user_id=other_user_id,
                        label="Other resume",
                        raw_text="another private resume",
                        parsed={},
                        status="reviewed",
                    ),
                    EvidenceItem(
                        id="00000000-0000-0000-0000-000000000006",
                        user_id=user_id,
                        resume_id=resume_id,
                        kind="project",
                        title="Python API project",
                        text="Built a Python API and wrote integration tests.",
                    ),
                    EvidenceItem(
                        id="00000000-0000-0000-0000-000000000007",
                        user_id=other_user_id,
                        resume_id=other_resume_id,
                        kind="project",
                        title="Private project",
                        text="B_USER_SECRET did unrelated work.",
                    ),
                ]
            )
            await db.commit()

    asyncio.run(seed())
    payload = {"internship_id": posting_id, "resume_id": resume_id}
    no_csrf = client.post("/retrieval/evidence", json=payload)
    assert no_csrf.status_code == 403

    own_response = client.post(
        "/retrieval/evidence",
        json=payload,
        headers={"X-CSRF-Token": csrf},
    )
    assert own_response.status_code == 200
    response_text = own_response.text
    assert "B_USER_SECRET" not in response_text
    assert "Python service development" in response_text
    assert own_response.json()["requirements"][0]["evidence"][0]["source_chunk_id"]
    assert own_response.json()["requirements"][0]["posting_source_chunk_id"]
    for strategy in ("keyword", "dense"):
        response = client.post(
            "/retrieval/evidence",
            json={**payload, "strategy": strategy},
            headers={"X-CSRF-Token": csrf},
        )
        assert response.status_code == 200
        assert response.json()["strategy"] == strategy

    other_resume = client.post(
        "/retrieval/evidence",
        json={"internship_id": posting_id, "resume_id": other_resume_id},
        headers={"X-CSRF-Token": csrf},
    )
    assert other_resume.status_code == 404
