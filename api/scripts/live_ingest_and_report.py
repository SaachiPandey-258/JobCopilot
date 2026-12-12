"""Live M4 ingestion, audit report, and blinded detector-positive labelling generator."""

import argparse
import asyncio
import csv
import json
import random
import re
from pathlib import Path
from typing import Any

import httpx
import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from app.internships.connectors import fetch_greenhouse, fetch_lever
from app.internships.extractor import extract_internship, is_internship
from app.internships.models import Internship
from app.internships.router import _greenhouse_posting, _lever_posting
from app.llm.client import RulesOnlyLLMClient

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BOARD = ROOT / "data" / "seed" / "company_tokens.yaml"
DEFAULT_LIVE = ROOT / "data" / "seed" / "live_internships.json"
DEFAULT_LABELS = ROOT / "eval" / "m4_postings_labelling_live.csv"
DEFAULT_REPORT = ROOT / "eval" / "m4_live_report.json"

INDIA_TERMS = (
    "india", "bangalore", "bengaluru", "mumbai", "delhi", "gurugram",
    "gurgaon", "hyderabad", "pune", "chennai", "noida", "kolkata",
    "ahmedabad",
)


def india_or_remote(location: str) -> bool:
    lowered = location.lower()
    return "remote" in lowered or "work from home" in lowered or any(
        term in lowered for term in INDIA_TERMS
    )


async def live_ingest(board: Path, output: Path) -> dict[str, Any]:
    data = yaml.safe_load(board.read_text())
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    llm = RulesOnlyLLMClient()
    postings: list[dict[str, Any]] = []
    errors: list[str] = []
    companies: set[str] = set()
    duplicates = 0
    async with httpx.AsyncClient(timeout=20.0) as client, factory() as db:
        seen_dedupe_hashes = set(
            (await db.execute(select(Internship.dedupe_hash))).scalars().all()
        )
        for provider in ("greenhouse", "lever"):
            for entry in data.get(provider, []):
                company = str(entry["name"])
                token = str(entry["token"])
                try:
                    raw_jobs = (
                        await fetch_greenhouse(token, client)
                        if provider == "greenhouse"
                        else await fetch_lever(token, client)
                    )
                except (httpx.HTTPError, ValueError) as exc:
                    errors.append(f"{company} ({provider}/{token}): {exc}")
                    await asyncio.sleep(1.0)
                    continue
                companies.add(company)
                for raw in raw_jobs:
                    posting = (
                        _greenhouse_posting(raw, company)
                        if provider == "greenhouse"
                        else _lever_posting(raw, company)
                    )
                    source_id = str(posting["source_id"])
                    if not source_id:
                        continue
                    extracted, _method, dedupe_hash = await extract_internship(
                        source=provider,
                        source_id=source_id,
                        company=str(posting["company"]),
                        title=str(posting["title"]),
                        location=str(posting["location"]),
                        description=str(posting["description"]),
                        url=str(posting["url"]),
                        published_at=None,
                        llm=llm,
                    )
                    flagged = is_internship(extracted.title, extracted.description)
                    record = {
                        "company": extracted.company,
                        "provider": provider,
                        "source_id": source_id,
                        "title": extracted.title,
                        "location": extracted.location,
                        "description": extracted.description,
                        "url": str(posting["url"]),
                        "is_internship": flagged,
                        "india_or_remote": india_or_remote(extracted.location),
                    }
                    postings.append(record)

                    existing = (
                        await db.execute(
                            select(Internship).where(
                                Internship.source == provider,
                                Internship.source_id == source_id,
                            )
                        )
                    ).scalar_one_or_none()
                    if existing is not None or dedupe_hash in seen_dedupe_hashes:
                        duplicates += 1
                        if existing is not None:
                            existing.company = extracted.company
                            existing.title = extracted.title
                            existing.location = extracted.location
                            existing.description = extracted.description
                            existing.skills = extracted.skills
                            existing.requirements = extracted.requirements
                            existing.stipend_inr_month = extracted.stipend_inr_month
                            existing.stipend_disclosed = extracted.stipend_disclosed
                            existing.remote = extracted.remote
                            existing.duration = extracted.duration
                            existing.deadline = extracted.deadline
                            existing.url = str(posting["url"])
                            existing.is_internship = flagged
                    else:
                        db.add(Internship(
                            source=provider,
                            source_id=source_id,
                            company=extracted.company,
                            title=extracted.title,
                            location=extracted.location,
                            description=extracted.description,
                            skills=extracted.skills,
                            requirements=extracted.requirements,
                            stipend_inr_month=extracted.stipend_inr_month,
                            stipend_disclosed=extracted.stipend_disclosed,
                            remote=extracted.remote,
                            duration=extracted.duration,
                            deadline=extracted.deadline,
                            url=str(posting["url"]),
                            published_at=None,
                            is_internship=flagged,
                            dedupe_hash=dedupe_hash,
                        ))
                        seen_dedupe_hashes.add(dedupe_hash)
                await asyncio.sleep(1.0)
        await db.commit()
    await engine.dispose()

    output.write_text(json.dumps(postings, indent=2))
    internships = [row for row in postings if row["is_internship"]]
    excluded = [row for row in postings if not row["is_internship"]]
    rng = random.Random(20261212)
    sample_internships = rng.sample(internships, min(10, len(internships)))
    sample_excluded = rng.sample(excluded, min(10, len(excluded)))
    report = {
        "companies_ingested": sorted(companies),
        "total_jobs": len(postings),
        "internships_found": len(internships),
        "india_or_remote": sum(1 for row in internships if row["india_or_remote"]),
        "filtered_out": len(excluded),
        "duplicates": duplicates,
        "errors": errors,
        "sample_internship_titles": [row["title"] for row in sample_internships],
        "sample_excluded_titles": [row["title"] for row in sample_excluded],
    }
    return report


def generate_labelling_file(live: Path, destination: Path) -> int:
    postings = json.loads(live.read_text())
    interns = [posting for posting in postings if posting["is_internship"]]
    interns.sort(
        key=lambda posting: (
            not posting["india_or_remote"],
            str(posting["company"]).lower(),
            str(posting["title"]).lower(),
        )
    )
    if not interns:
        raise RuntimeError("No detector-positive postings are available for labelling")

    postings_dir = destination.parent / "postings"
    postings_dir.mkdir(parents=True, exist_ok=True)
    fieldnames = (
        "posting_id", "provider", "company", "title", "location",
        "posting_url", "full_text_file",
        "expected_stipend_inr_month",
        "stipend_disclosed", "expected_duration", "expected_skills",
        "expected_deadline", "expected_remote",
    )
    with destination.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        for index, posting in enumerate(interns, start=1):
            raw_id = re.sub(r"[^A-Za-z0-9_-]+", "-", str(posting["source_id"])).strip("-")
            posting_id = f"{index:03d}-{raw_id}"
            text_path = postings_dir / f"{posting_id}.txt"
            text_path.write_text(
                (
                    f"Company: {posting['company']}\n"
                    f"Title: {posting['title']}\n"
                    f"Location: {posting['location']}\n"
                    f"Posting URL: {posting['url']}\n\n"
                    f"{posting['description']}\n"
                ),
                encoding="utf-8",
            )
            writer.writerow({
                "posting_id": posting_id,
                "provider": posting["provider"],
                "company": posting["company"],
                "title": posting["title"],
                "location": posting["location"],
                "posting_url": posting["url"],
                "full_text_file": str(text_path.relative_to(destination.parent.parent)),
                "expected_stipend_inr_month": "not stated",
                "stipend_disclosed": "not stated",
                "expected_duration": "not stated",
                "expected_skills": "not stated",
                "expected_deadline": "not stated",
                "expected_remote": "not stated",
            })
    return len(interns)


def generate_audit_files(live: Path, duplicate_output: Path, recall_output: Path) -> None:
    postings = json.loads(live.read_text())
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for posting in postings:
        key = (
            str(posting["company"]).strip().lower(),
            re.sub(r"\W+", " ", str(posting["title"]).strip().lower()).strip(),
            str(posting["location"]).strip().lower(),
        )
        groups.setdefault(key, []).append(posting)
    duplicate_groups = [
        {
            "title": values[0]["title"],
            "company": values[0]["company"],
            "locations": sorted({str(value["location"]) for value in values}),
            "providers": sorted({str(value["provider"]) for value in values}),
            "source_ids": [str(value["source_id"]) for value in values],
        }
        for values in groups.values()
        if len(values) > 1
    ]
    duplicate_output.write_text(json.dumps(duplicate_groups, indent=2))

    pattern = re.compile(
        r"intern|trainee|apprentice|graduate|student|campus|fresher|early\s*career|co[- ]?op",
        re.I,
    )
    recall_matches = [
        {
            "company": posting["company"],
            "title": posting["title"],
            "provider": posting["provider"],
            "location": posting["location"],
            "description_prefix": posting["description"][:200],
        }
        for posting in postings
        if not posting["is_internship"]
        and pattern.search(
            f"{posting['title']}\n{posting['description'][:200]}"
        )
    ]
    recall_output.write_text(json.dumps(recall_matches, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run M4 live ingestion and generate labelling data"
    )
    parser.add_argument("--board", type=Path, default=DEFAULT_BOARD)
    parser.add_argument("--live-output", type=Path, default=DEFAULT_LIVE)
    parser.add_argument("--labelling-output", type=Path, default=DEFAULT_LABELS)
    parser.add_argument("--report-output", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()
    report = asyncio.run(live_ingest(args.board, args.live_output))
    count = generate_labelling_file(args.live_output, args.labelling_output)
    generate_audit_files(
        args.live_output,
        ROOT / "eval" / "m4_duplicate_groups.json",
        ROOT / "eval" / "m4_excluded_recall_matches.json",
    )
    final_report = {"labelling_rows": count, **report}
    args.report_output.write_text(json.dumps(final_report, indent=2))
    print(json.dumps(final_report, indent=2))


if __name__ == "__main__":
    main()
