"""Cap-limited check of the real hosted-model path (run from the repo root).

    PYTHONPATH=api api/.venv/bin/python api/scripts/llm_crosscheck.py --max-calls 10

Uses the synthetic sample resume and one real public posting only. The key is read from
.env by the normal settings and is never printed. Every provider call goes through one
counter, so the total can never pass --max-calls. Failed calls are reported and excluded
from every score.
"""

import argparse
import asyncio
import importlib.util
import json
import sys
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "api"))
sys.path.insert(0, str(ROOT / "eval"))

from app.core.config import settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.internships.extractor import extract_requirements, extract_skills  # noqa: E402
from app.internships.models import Internship  # noqa: E402
from app.llm import client as llm_module  # noqa: E402
from app.llm.client import get_llm_client  # noqa: E402
from app.main import app  # noqa: E402
from app.resumes.models import Resume  # noqa: E402
from app.resumes.parser import parse_resume_rules  # noqa: E402
from app.resumes.router import build_evidence_items  # noqa: E402


def _category(raw: str) -> str:
    """Failure/format category only: never any resume or posting text."""
    try:
        data = json.loads(raw)
    except ValueError:
        return "not JSON"
    if not isinstance(data, dict):
        return "JSON but not an object"
    return f"action={data.get('action')!r} keys={sorted(data)}"


class Budget:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.used = 0
        self.failed = 0
        self.ok = 0
        self.outcomes: list[str] = []
        self.raw_samples: list[str] = []


def install_counter(budget: Budget) -> None:
    original_raw = llm_module.HostedOrLocalLLMClient._raw_complete

    async def raw_logged(self: Any, *args: Any, **kwargs: Any) -> Any:
        raw = await original_raw(self, *args, **kwargs)
        if isinstance(raw, str):
            budget.raw_samples.append(_category(raw))
        return raw

    llm_module.HostedOrLocalLLMClient._raw_complete = raw_logged  # type: ignore[method-assign]
    original = llm_module.HostedOrLocalLLMClient.generate_structured

    async def counted(self: Any, **kwargs: Any) -> Any:
        if budget.used >= budget.limit:
            self.last_outcome = "skipped"
            return None
        result = await original(self, **kwargs)
        budget.used += (
            self.last_provider_call_count
        )  # real provider requests, retries and fallbacks included
        budget.outcomes.append(str(self.last_outcome))
        if result is None:
            budget.failed += 1
        else:
            budget.ok += 1
        return result

    llm_module.HostedOrLocalLLMClient.generate_structured = counted  # type: ignore[method-assign]


def run_draft(budget: Budget, posting_title: str) -> dict[str, object]:
    live = json.loads((ROOT / "data/seed/live_internships.json").read_text())
    record = next(
        p for p in live if posting_title.lower() in p["title"].lower() and p["is_internship"]
    )
    resume_text = (ROOT / "data/seed/sample_resumes/swe_chronological.txt").read_text()
    parsed = parse_resume_rules(resume_text)

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def init() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(init())

    async def override_db() -> AsyncGenerator[AsyncSession, None]:
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_llm_client] = lambda: llm_module.HostedOrLocalLLMClient(
        settings.llm_provider
    )
    client = TestClient(app)
    signed = client.post(
        "/auth/signup",
        json={
            "name": "Synthetic Student",
            "email": "synthetic@example.com",
            "password": "strongpassword123",
        },
    ).json()
    csrf, user_id = signed["csrf_token"], signed["user"]["id"]

    async def seed() -> None:
        async with factory() as db:
            db.add(
                Internship(
                    id="live-post",
                    source=record["provider"],
                    source_id=record["source_id"],
                    company=record["company"],
                    title=record["title"],
                    location=record["location"],
                    description=record["description"],
                    skills=extract_skills(record["description"]),
                    requirements=extract_requirements(record["description"]),
                    stipend_disclosed=False,
                    remote=False,
                    url=record["url"],
                    is_internship=True,
                    dedupe_hash="c" * 64,
                )
            )
            db.add(
                Resume(
                    id="syn",
                    user_id=user_id,
                    label="Synthetic",
                    raw_text=resume_text,
                    parsed=parsed.model_dump(),
                    status="ready",
                )
            )
            await db.flush()
            for item in build_evidence_items(user_id=user_id, resume_id="syn", parsed=parsed):
                db.add(item)
            await db.commit()

    asyncio.run(seed())
    before = budget.used
    response = client.post(
        "/fit/note", headers={"X-CSRF-Token": csrf}, json={"internship_id": "live-post"}
    )
    body = response.json()
    resume_lines = {line.strip() for line in resume_text.splitlines() if line.strip()}
    note_lines = [ln.strip("-• ").strip() for ln in body.get("note", "").splitlines() if ln.strip()]
    quoted = [
        ln
        for ln in note_lines
        if len(ln) > 40 and ln in {r.strip("-• ").strip() for r in resume_lines}
    ]
    app.dependency_overrides.clear()
    asyncio.run(engine.dispose())
    return {
        "posting": f"{record['company']} / {record['title']}",
        "http_status": response.status_code,
        "calls_used": budget.used - before,
        "message": body.get("message"),
        "note_chars": len(body.get("note", "")),
        "resume_lines_quoted_verbatim": len(quoted),
        "every_quoted_line_is_in_the_resume": all(
            q in {r.strip("-• ").strip() for r in resume_lines} for q in quoted
        ),
    }


def run_extraction(budget: Budget) -> dict[str, object]:
    spec = importlib.util.spec_from_file_location("m4_llm", ROOT / "eval" / "evaluate_m4_llm.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    report = asyncio.run(module.evaluate(cache_only=False))
    held = report["split_results"]["held_out_014_026"]
    return {
        "held_out_rows_attempted": held["attempted_provider_rows"],
        "held_out_rows_succeeded": held["successful_provider_rows"],
        "cached_successes": held["cached_successes"],
        "rules_on_paired_rows": held["paired_rules_metrics"],
        "llm_on_successful_rows": held["llm_metrics_successful_rows_only"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-calls", type=int, default=10)
    parser.add_argument("--draft-calls", type=int, default=6)
    parser.add_argument("--posting", default="Backend Interns")
    args = parser.parse_args()
    settings.llm_retry_attempts = 1
    budget = Budget(args.max_calls)
    install_counter(budget)
    # The draft phase gets its own ceiling inside the same overall cap.
    budget.limit = args.draft_calls
    draft = run_draft(budget, args.posting)
    print(
        json.dumps(
            {
                "draft_phase": draft,
                "calls_used_so_far": budget.used,
                "outcomes": budget.outcomes, "raw": budget.raw_samples[:2],
                "failed_so_far": budget.failed,
            },
            indent=2,
        ),
        flush=True,
    )
    budget.limit = args.max_calls
    extraction = run_extraction(budget)
    print(
        json.dumps(
            {
                "provider": settings.llm_provider,
                "calls_used": budget.used,
                "calls_ok": budget.ok,
                "calls_failed": budget.failed,
                "draft": draft,
                "extraction": extraction,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
