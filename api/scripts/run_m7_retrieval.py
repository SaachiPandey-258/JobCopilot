"""Generate recorded rankings for all M7 strategies from a private labels/query CSV."""

import argparse
import asyncio
import csv
from collections import defaultdict
from pathlib import Path
from typing import TypedDict

from sqlalchemy import select

from app.db.session import async_session_factory, engine
from app.internships.models import Internship
from app.retrieval.service import (
    ensure_posting_index,
    ensure_resume_index,
    retrieve_posting_chunks,
    retrieve_resume_evidence,
)

ROOT = Path(__file__).resolve().parents[2]
PRIVATE_DIR = ROOT / "eval" / "private"
STRATEGIES = ("keyword", "dense", "hybrid")
RUN_FIELDS = ["split", "source_type", "query_id", "strategy", "document_id", "score"]


class QueryRow(TypedDict):
    split: str
    source_type: str
    query_id: str
    query_text: str
    document_id: str
    relevance: str
    internship_id: str
    user_id: str
    resume_id: str


def _read_queries(path: Path) -> dict[tuple[str, str, str], list[QueryRow]]:
    grouped: dict[tuple[str, str, str], list[QueryRow]] = defaultdict(list)
    with path.open(newline="", encoding="utf-8") as stream:
        for raw in csv.DictReader(stream):
            row = QueryRow(
                split=raw["split"].strip(),
                source_type=raw["source_type"].strip(),
                query_id=raw["query_id"].strip(),
                query_text=raw["query_text"].strip(),
                document_id=raw.get("document_id", "").strip(),
                relevance=raw.get("relevance", "").strip(),
                internship_id=raw.get("internship_id", "").strip(),
                user_id=raw.get("user_id", "").strip(),
                resume_id=raw.get("resume_id", "").strip(),
            )
            if row["split"] not in {"train", "held_out"}:
                raise ValueError(f"Unknown split in query row: {row['split']}")
            grouped[(row["split"], row["source_type"], row["query_id"])].append(row)
    return grouped


async def generate_runs(
    queries: dict[tuple[str, str, str], list[QueryRow]],
) -> list[dict[str, str | float]]:
    output: list[dict[str, str | float]] = []
    async with async_session_factory() as db:
        for (split, source_type, query_id), rows in queries.items():
            query_texts = {row["query_text"] for row in rows}
            if len(query_texts) != 1:
                raise ValueError(f"Query text differs within {query_id}")
            query_text = next(iter(query_texts))
            if source_type == "resume":
                user_ids = {row["user_id"] for row in rows}
                resume_ids = {row["resume_id"] for row in rows}
                if len(user_ids) != 1 or len(resume_ids) != 1:
                    raise ValueError(f"Resume ownership fields differ within {query_id}")
                user_id = next(iter(user_ids))
                resume_id = next(iter(resume_ids))
                if not user_id or not resume_id:
                    raise ValueError(f"Resume query {query_id} is missing owner or resume ID")
                await ensure_resume_index(db, user_id=user_id, resume_id=resume_id)
            elif source_type == "posting":
                internship_ids = sorted(
                    {row["internship_id"] for row in rows if row["internship_id"]}
                )
                if not internship_ids:
                    raise ValueError(f"Posting query {query_id} has no internship IDs")
                postings = (
                    await db.execute(
                        select(Internship).where(Internship.id.in_(internship_ids))
                    )
                ).scalars().all()
                for posting in postings:
                    await ensure_posting_index(db, posting)
            else:
                raise ValueError(f"Unsupported source type {source_type!r}")
            await db.commit()

            for strategy in STRATEGIES:
                if source_type == "resume":
                    ranked = await retrieve_resume_evidence(
                        db,
                        user_id=user_id,
                        resume_id=resume_id,
                        query=query_text,
                        strategy=strategy,
                        limit=100,
                    )
                    results = [
                        (item.chunk.id, item.score)
                        for item in ranked
                    ]
                else:
                    ranked_postings = await retrieve_posting_chunks(
                        db,
                        query=query_text,
                        strategy=strategy,
                        limit=max(20, len(internship_ids) * 20),
                        internship_ids=internship_ids,
                    )
                    scores_by_posting: dict[str, float] = {}
                    for item in ranked_postings:
                        if item.chunk.internship_id is not None:
                            scores_by_posting[item.chunk.internship_id] = max(
                                item.score,
                                scores_by_posting.get(item.chunk.internship_id, float("-inf")),
                            )
                    results = sorted(
                        scores_by_posting.items(),
                        key=lambda item: item[1],
                        reverse=True,
                    )
                output.extend(
                    {
                        "split": split,
                        "source_type": source_type,
                        "query_id": query_id,
                        "strategy": strategy,
                        "document_id": document_id,
                        "score": score,
                    }
                    for document_id, score in results
                )
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, default=PRIVATE_DIR / "m7_labels.csv")
    parser.add_argument("--output", type=Path, default=PRIVATE_DIR / "m7_runs.csv")
    args = parser.parse_args()
    labels_path = args.labels.resolve()
    output_path = args.output.resolve()
    if not labels_path.is_relative_to(PRIVATE_DIR.resolve()):
        raise ValueError(f"Input may contain personal data; use {PRIVATE_DIR}")
    if not output_path.is_relative_to(PRIVATE_DIR.resolve()):
        raise ValueError(f"Runs must be written under {PRIVATE_DIR}")
    queries = _read_queries(labels_path)
    try:
        rows = asyncio.run(generate_runs(queries))
    finally:
        asyncio.run(engine.dispose())
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=RUN_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} strategy rankings to {output_path}")


if __name__ == "__main__":
    main()
