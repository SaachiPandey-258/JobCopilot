"""CLI entry point for M4 public ATS ingestion."""

import argparse
import asyncio
import json

import httpx

from app.internships.connectors import fetch_greenhouse, fetch_lever
from app.internships.extractor import extract_internship
from app.internships.router import _greenhouse_posting, _lever_posting
from app.llm.client import get_llm_client


async def ingest(provider: str, token: str) -> list[dict[str, object]]:
    async with httpx.AsyncClient(timeout=20.0) as client:
        raw_postings = (
            await fetch_greenhouse(token, client)
            if provider == "greenhouse"
            else await fetch_lever(token, client)
        )
    llm = get_llm_client()
    output: list[dict[str, object]] = []
    for raw in raw_postings:
        posting = (
            _greenhouse_posting(raw, token)
            if provider == "greenhouse"
            else _lever_posting(raw, token)
        )
        extracted, method, dedupe = await extract_internship(
            source=provider,
            source_id=str(posting["source_id"]),
            company=str(posting["company"]),
            title=str(posting["title"]),
            location=str(posting["location"]),
            description=str(posting["description"]),
            url=str(posting["url"]),
            published_at=None,
            llm=llm,
        )
        output.append({
            "source": provider,
            "source_id": posting["source_id"],
            "dedupe_hash": dedupe,
            "parse_method": method,
            **extracted.model_dump(),
        })
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest internships from a public ATS")
    parser.add_argument("provider", choices=["greenhouse", "lever"])
    parser.add_argument("token", help="Greenhouse board token or Lever site token")
    args = parser.parse_args()
    print(json.dumps(asyncio.run(ingest(args.provider, args.token)), indent=2))


if __name__ == "__main__":
    main()
