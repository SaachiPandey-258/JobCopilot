"""Create a private CSV of resume evidence candidates for manual relevance labels."""

import argparse
import asyncio
import csv
import hashlib
from pathlib import Path

from sqlalchemy import select

from app.db.session import async_session_factory, engine
from app.internships.models import Internship
from app.matching.models import UserInternshipAction
from app.resumes.models import Resume, RoleResume
from app.retrieval.service import (
    ensure_posting_index,
    ensure_resume_index,
    retrieve_resume_evidence,
)

ROOT = Path(__file__).resolve().parents[2]
PRIVATE_DIR = ROOT / "eval" / "private"
FIELDS = [
    "split",
    "source_type",
    "query_id",
    "query_text",
    "document_id",
    "relevance",
    "internship_id",
    "user_id",
    "resume_id",
    "requirement",
    "section_label",
    "evidence_text",
    "feed_feedback",
]


def _split(dedupe_hash: str) -> str:
    bucket = int(hashlib.sha256(dedupe_hash.encode()).hexdigest()[:8], 16) % 5
    return "held_out" if bucket == 0 else "train"


async def create_candidates(user_id: str, output: Path, limit: int) -> int:
    async with async_session_factory() as db:
        resume_mapping = (
            await db.execute(
                select(RoleResume).where(
                    RoleResume.user_id == user_id,
                    RoleResume.is_default.is_(True),
                )
            )
        ).scalar_one_or_none()
        if resume_mapping is not None:
            resume = (
                await db.execute(
                    select(Resume).where(
                        Resume.id == resume_mapping.resume_id,
                        Resume.user_id == user_id,
                        Resume.status == "reviewed",
                    )
                )
            ).scalar_one_or_none()
        else:
            resume = None
        if resume is None:
            resume = (
                await db.execute(
                    select(Resume)
                    .where(Resume.user_id == user_id, Resume.status == "reviewed")
                    .order_by(Resume.created_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
        if resume is None:
            raise ValueError(f"No reviewed resume found for user {user_id}")

        candidates = (
            await db.execute(
                select(Internship, UserInternshipAction.feedback)
                .join(
                    UserInternshipAction,
                    UserInternshipAction.internship_id == Internship.id,
                )
                .where(
                    UserInternshipAction.user_id == user_id,
                    UserInternshipAction.feedback.is_not(None),
                    Internship.is_internship.is_(True),
                )
                .order_by(Internship.id)
            )
        ).all()
        for posting, _feedback in candidates:
            await ensure_posting_index(db, posting)
        resume_chunks = await ensure_resume_index(
            db,
            user_id=user_id,
            resume_id=resume.id,
        )
        await db.commit()
        if not resume_chunks:
            raise ValueError("The reviewed resume has no evidence items to label")

        output.parent.mkdir(parents=True, exist_ok=True)
        count = 0
        with output.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS)
            writer.writeheader()
            for posting, feedback in candidates:
                requirements = posting.requirements or posting.skills
                split = _split(posting.dedupe_hash)
                for index, requirement in enumerate(requirements, start=1):
                    query_id = f"evidence:{posting.id}:{index}"
                    ranked = await retrieve_resume_evidence(
                        db,
                        user_id=user_id,
                        resume_id=resume.id,
                        query=requirement,
                        strategy="hybrid",
                        limit=limit,
                    )
                    for item in ranked:
                        writer.writerow(
                            {
                                "split": split,
                                "source_type": "resume",
                                "query_id": query_id,
                                "query_text": requirement,
                                "document_id": item.chunk.id,
                                "relevance": "",
                                "internship_id": posting.id,
                                "user_id": user_id,
                                "resume_id": resume.id,
                                "requirement": requirement,
                                "section_label": item.chunk.section_label,
                                "evidence_text": item.chunk.text,
                                "feed_feedback": feedback,
                            }
                        )
                        count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user-id", required=True)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--output", type=Path, default=PRIVATE_DIR / "m7_evidence_labels.csv")
    args = parser.parse_args()
    if not 1 <= args.limit <= 20:
        raise ValueError("--limit must be between 1 and 20")
    output = args.output.resolve()
    if not output.is_relative_to(PRIVATE_DIR.resolve()):
        raise ValueError(f"CSV contains resume text; output under {PRIVATE_DIR}")
    try:
        count = asyncio.run(create_candidates(args.user_id, output, args.limit))
    finally:
        asyncio.run(engine.dispose())
    print(f"Created {count} evidence candidates at {output}; fill relevance with 0-3 labels.")


if __name__ == "__main__":
    main()
