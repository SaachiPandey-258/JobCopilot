"""Evaluate M4 rules extraction against the owner's labelled live postings."""

import asyncio
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_ROOT = ROOT / "api"
sys.path.insert(0, str(API_ROOT))

from app.internships.extractor import extract_internship  # noqa: E402
from app.llm.client import RulesOnlyLLMClient  # noqa: E402


def normalized_expected(value: str) -> str:
    value = value.strip()
    return "" if value.lower() in {"", "not stated", "none"} else value


def skill_set(value: str) -> set[str]:
    return {
        item.strip().lower()
        for item in value.split("|")
        if item.strip() and item.strip().lower() != "not stated"
    }


def parse_stipend(value: str) -> int | None:
    value = value.strip()
    if value.lower() in {"", "not stated", "none", "false"}:
        return None
    digits = "".join(char for char in value if char.isdigit())
    return int(digits) if digits else None


async def evaluate(labelled: Path, live: Path) -> dict[str, object]:
    postings = json.loads(live.read_text())
    labels = list(csv.DictReader(labelled.open(newline="")))
    by_id = {
        str(posting["source_id"]): posting
        for posting in postings
    }

    n = len(labels)
    stipend_exact = 0
    disclosed_exact = 0
    duration_exact = 0
    deadline_exact = 0
    skill_exact = 0
    tp = fp = fn = 0
    unmatched: list[str] = []

    for label in labels:
        source_id = label["posting_id"].split("-", 1)[1]
        posting = by_id.get(source_id)
        if posting is None:
            unmatched.append(label["posting_id"])
            continue

        extracted, _, _ = await extract_internship(
            source=posting["provider"],
            source_id=source_id,
            company=posting["company"],
            title=posting["title"],
            location=posting["location"],
            description=posting["description"],
            url=posting["url"],
            published_at=None,
            llm=RulesOnlyLLMClient(),
        )

        truth_stipend = parse_stipend(label["expected_stipend_inr_month"])
        truth_disclosed = label["stipend_disclosed"].strip().lower() == "true"
        stipend_exact += (
            extracted.stipend_inr_month == truth_stipend
            and extracted.stipend_disclosed == truth_disclosed
        )
        disclosed_exact += extracted.stipend_disclosed == truth_disclosed

        duration_exact += (extracted.duration or "") == normalized_expected(
            label["expected_duration"]
        )
        deadline_exact += (extracted.deadline or "") == normalized_expected(
            label["expected_deadline"]
        )

        expected_skills = skill_set(label["expected_skills"])
        predicted_skills = {skill.strip().lower() for skill in extracted.skills}
        skill_exact += expected_skills == predicted_skills
        tp += len(expected_skills & predicted_skills)
        fp += len(predicted_skills - expected_skills)
        fn += len(expected_skills - predicted_skills)

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    matched = n - len(unmatched)
    return {
        "rows": n,
        "matched_rows": matched,
        "unmatched_posting_ids": unmatched,
        "stipend": {
            "exact_match": stipend_exact,
            "denominator": matched,
            "accuracy": stipend_exact / matched if matched else 0.0,
        },
        "stipend_disclosed": {
            "exact_match": disclosed_exact,
            "denominator": matched,
            "accuracy": disclosed_exact / matched if matched else 0.0,
        },
        "duration": {
            "exact_match": duration_exact,
            "denominator": matched,
            "accuracy": duration_exact / matched if matched else 0.0,
        },
        "skills": {
            "exact_row_match": skill_exact,
            "denominator": matched,
            "exact_row_accuracy": skill_exact / matched if matched else 0.0,
            "micro_precision": precision,
            "micro_recall": recall,
            "micro_f1": f1,
            "tp": tp,
            "fp": fp,
            "fn": fn,
        },
        "deadline": {
            "exact_match": deadline_exact,
            "denominator": matched,
            "accuracy": deadline_exact / matched if matched else 0.0,
        },
    }


def main() -> None:
    labelled = ROOT / "eval" / "m4_postings_labelled_live.csv"
    live = ROOT / "data" / "seed" / "live_internships.json"
    result = asyncio.run(evaluate(labelled, live))
    output = ROOT / "eval" / "m4_accuracy.json"
    output.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
