"""Export one user's feed thumbs up/down as private retrieval evaluation labels."""

import argparse
import asyncio
import csv
import hashlib
from pathlib import Path

from sqlalchemy import select

from app.db.session import async_session_factory, engine
from app.internships.models import Internship
from app.matching.models import UserInternshipAction
from app.onboarding.models import UserPreferences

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
]


def _split(dedupe_hash: str) -> str:
    bucket = int(hashlib.sha256(dedupe_hash.encode()).hexdigest()[:8], 16) % 5
    return "held_out" if bucket == 0 else "train"


async def export_labels(user_id: str, output: Path) -> int:
    async with async_session_factory() as db:
        preferences = (
            await db.execute(
                select(UserPreferences).where(UserPreferences.user_id == user_id)
            )
        ).scalar_one_or_none()
        if preferences is None:
            raise ValueError(f"No preferences found for user {user_id}")
        actions = (
            await db.execute(
                select(UserInternshipAction, Internship)
                .join(Internship, Internship.id == UserInternshipAction.internship_id)
                .where(
                    UserInternshipAction.user_id == user_id,
                    UserInternshipAction.feedback.is_not(None),
                )
                .order_by(Internship.id)
            )
        ).all()

    profile_query = (
        f"Target roles: {', '.join(preferences.roles)}. "
        f"Preferred skills: {', '.join(preferences.skills)}. "
        f"Locations: {', '.join(preferences.locations)}."
    )
    grouped: dict[str, list[tuple[UserInternshipAction, Internship]]] = {
        "train": [],
        "held_out": [],
    }
    for action, posting in actions:
        grouped[_split(posting.dedupe_hash)].append((action, posting))

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for split, rows in grouped.items():
            query_id = f"feed_preferences_{split}"
            for action, posting in rows:
                writer.writerow(
                    {
                        "split": split,
                        "source_type": "posting",
                        "query_id": query_id,
                        "query_text": profile_query,
                        "document_id": posting.id,
                        "relevance": int(action.feedback == "relevant"),
                        "internship_id": posting.id,
                        "user_id": user_id,
                        "resume_id": "",
                        "requirement": "",
                        "section_label": "",
                        "evidence_text": "",
                    }
                )
    return len(actions)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user-id", required=True)
    parser.add_argument("--output", type=Path, default=PRIVATE_DIR / "m7_labels.csv")
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(PRIVATE_DIR.resolve()):
        raise ValueError(
            f"Evaluation labels contain private preferences; output under {PRIVATE_DIR}"
        )
    try:
        count = asyncio.run(export_labels(args.user_id, output))
    finally:
        asyncio.run(engine.dispose())
    print(f"Exported {count} feed-feedback labels to {output}")


if __name__ == "__main__":
    main()
