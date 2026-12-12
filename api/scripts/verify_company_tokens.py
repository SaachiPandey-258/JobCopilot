"""Verify candidate Greenhouse and Lever company tokens with live public APIs."""

import argparse
import asyncio
from pathlib import Path
from typing import Any

import httpx
import yaml

from app.internships.connectors import fetch_greenhouse, fetch_lever
from app.internships.extractor import is_internship
from app.internships.router import _greenhouse_posting, _lever_posting

DEFAULT_CANDIDATES = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "seed"
    / "candidate_company_tokens.yaml"
)


def is_india_or_remote(location: str) -> bool:
    lowered = location.lower()
    india_terms = (
        "india",
        "bangalore",
        "bengaluru",
        "mumbai",
        "delhi",
        "gurugram",
        "gurgaon",
        "hyderabad",
        "pune",
        "chennai",
        "noida",
        "kolkata",
        "ahmedabad",
    )
    return (
        "remote" in lowered
        or "work from home" in lowered
        or any(term in lowered for term in india_terms)
    )


async def verify(path: Path, delay_seconds: float) -> list[dict[str, Any]]:
    with path.open() as stream:
        data = yaml.safe_load(stream)
    rows: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=20.0) as client:
        for provider in ("greenhouse", "lever"):
            for entry in data.get(provider, []):
                name = str(entry["name"])
                token = str(entry["token"])
                try:
                    jobs = (
                        await fetch_greenhouse(token, client)
                        if provider == "greenhouse"
                        else await fetch_lever(token, client)
                    )
                    normalized = [
                        _greenhouse_posting(job, token)
                        if provider == "greenhouse"
                        else _lever_posting(job, token)
                        for job in jobs
                    ]
                    internships = [
                        posting
                        for posting in normalized
                        if is_internship(str(posting["title"]), str(posting["description"]))
                    ]
                    india_remote = sum(
                        1 for posting in internships
                        if is_india_or_remote(str(posting["location"]))
                    )
                    rows.append({
                        "company": name,
                        "provider": provider,
                        "token": token,
                        "worked": True,
                        "total_jobs": len(jobs),
                        "internships": len(internships),
                        "india_or_remote": india_remote,
                        "error": "",
                    })
                except (httpx.HTTPError, ValueError) as exc:
                    rows.append({
                        "company": name,
                        "provider": provider,
                        "token": token,
                        "worked": False,
                        "total_jobs": 0,
                        "internships": 0,
                        "india_or_remote": 0,
                        "error": str(exc),
                    })
                await asyncio.sleep(delay_seconds)
    return rows


def print_table(rows: list[dict[str, Any]]) -> None:
    headers = (
        "Company",
        "Provider",
        "Token",
        "Worked",
        "Jobs",
        "Internships",
        "India/Remote",
    )
    keys = (
        "company",
        "provider",
        "token",
        "worked",
        "total_jobs",
        "internships",
        "india_or_remote",
    )
    widths = [
        max([len(header), *(len(str(row[key])) for row in rows)])
        for header, key in zip(headers, keys, strict=True)
    ]
    print(" | ".join(header.ljust(widths[index]) for index, header in enumerate(headers)))
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        print(" | ".join(str(row[key]).ljust(widths[index]) for index, key in enumerate(keys)))


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify unverified M4 company job-board tokens")
    parser.add_argument("--candidates", type=Path, default=DEFAULT_CANDIDATES)
    parser.add_argument("--delay-seconds", type=float, default=1.0)
    args = parser.parse_args()
    rows = asyncio.run(verify(args.candidates, args.delay_seconds))
    print_table(rows)
    failed = [row for row in rows if not row["worked"]]
    if failed:
        print("\nFailed:")
        for row in failed:
            print(f"- {row['company']} ({row['provider']}, {row['token']}): {row['error']}")


if __name__ == "__main__":
    main()
