"""Compare M4 skill extraction with owner labels using recorded posting text."""

import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import TypedDict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from app.internships.extractor import extract_skills  # noqa: E402
from app.onboarding.vocabulary import load_skills_vocabulary, normalize_skill  # noqa: E402

TRAIN_IDS = set(range(1, 14))
NAME_EQUIVALENTS = {
    "data structures and algorithms": "data structures & algorithms",
    "nlp": "natural language processing",
    "rest api": "rest apis",
}
BASELINE_METRICS: dict[str, dict[str, float | int]] = {
    "train_001_013": {
        "tp": 30,
        "fp": 29,
        "fn": 24,
        "precision": 0.5084745762711864,
        "recall": 0.5555555555555556,
        "f1": 0.5309734513274337,
    },
    "held_out_014_026": {
        "tp": 39,
        "fp": 29,
        "fn": 19,
        "precision": 0.5735294117647058,
        "recall": 0.6724137931034483,
        "f1": 0.6190476190476191,
    },
}


class LabelRow(TypedDict):
    posting_id: str
    expected_skills: str
    full_text_file: str


def _label_skills(value: str) -> set[str]:
    return {
        skill.strip()
        for skill in value.split("|")
        if skill.strip() and skill.strip().casefold() != "not stated"
    }


def _skill_key(skill: str) -> str:
    lowered = skill.strip().casefold()
    lowered = NAME_EQUIVALENTS.get(lowered, lowered)
    return normalize_skill(lowered).casefold()


def _vocabulary_names() -> set[str]:
    return {
        normalize_skill(candidate).casefold()
        for entry in load_skills_vocabulary()
        for candidate in [entry["name"], *entry["aliases"]]
    }


def _metrics(
    true_positive: int,
    false_positive: int,
    false_negative: int,
) -> dict[str, float | int]:
    precision = (
        true_positive / (true_positive + false_positive)
        if true_positive + false_positive
        else 0
    )
    recall = (
        true_positive / (true_positive + false_negative)
        if true_positive + false_negative
        else 0
    )
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
    return {
        "tp": true_positive,
        "fp": false_positive,
        "fn": false_negative,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def evaluate() -> dict[str, object]:
    labels_path = ROOT / "eval" / "m4_postings_labelled_live.csv"
    rows = list(csv.DictReader(labels_path.open(newline="", encoding="utf-8")))
    vocabulary = _vocabulary_names()
    row_reports: list[dict[str, object]] = []
    category_totals: Counter[str] = Counter()
    split_data: dict[str, list[int]] = {
        "train_001_013": [0, 0, 0],
        "held_out_014_026": [0, 0, 0],
    }

    for row in rows:
        label = LabelRow(
            posting_id=row["posting_id"],
            expected_skills=row["expected_skills"],
            full_text_file=row["full_text_file"],
        )
        text = (ROOT / label["full_text_file"]).read_text(encoding="utf-8")
        expected = _label_skills(label["expected_skills"])
        predicted = set(extract_skills(text))
        expected_by_key = {_skill_key(skill): skill for skill in expected}
        predicted_by_key = {_skill_key(skill): skill for skill in predicted}
        matched_keys = expected_by_key.keys() & predicted_by_key.keys()
        issues: list[dict[str, str]] = []

        for key in sorted(matched_keys):
            expected_name = expected_by_key[key]
            predicted_name = predicted_by_key[key]
            if expected_name.casefold() != predicted_name.casefold():
                issues.append(
                    {
                        "category": "naming",
                        "expected": expected_name,
                        "predicted": predicted_name,
                    }
                )

        for key, expected_name in sorted(expected_by_key.items()):
            if key in matched_keys:
                continue
            category = "genuine miss" if key in vocabulary else "vocabulary gap"
            issues.append(
                {
                    "category": category,
                    "expected": expected_name,
                    "predicted": "",
                }
            )

        for key, predicted_name in sorted(predicted_by_key.items()):
            if key not in matched_keys:
                issues.append(
                    {
                        "category": "false positive",
                        "expected": "",
                        "predicted": predicted_name,
                    }
                )

        for issue in issues:
            category_totals[issue["category"]] += 1

        split_name = (
            "train_001_013"
            if int(label["posting_id"].split("-", 1)[0]) in TRAIN_IDS
            else "held_out_014_026"
        )
        split_counts = split_data[split_name]
        split_counts[0] += len(matched_keys)
        split_counts[1] += len(predicted_by_key.keys() - matched_keys)
        split_counts[2] += len(expected_by_key.keys() - matched_keys)
        row_reports.append(
            {
                "posting_id": label["posting_id"],
                "company": row["company"],
                "title": row["title"],
                "split": split_name,
                "expected": sorted(expected),
                "predicted": sorted(predicted),
                "issues": issues,
            }
        )

    return {
        "dataset": "eval/m4_postings_labelled_live.csv and its full_text_file values",
        "train_rows": "001-013",
        "held_out_rows": "014-026",
        "labelled_rows": len(rows),
        "categories": dict(sorted(category_totals.items())),
        "baseline_metrics_before_train_only_pass": BASELINE_METRICS,
        "metrics": {
            split_name: _metrics(*counts)
            for split_name, counts in split_data.items()
        },
        "split_caveat": (
            "Rows 004 and 021 have identical posting bodies but fall in different splits; "
            "held-out results are contaminated by this duplicate and are not an independent "
            "generalization estimate."
        ),
        "rows": row_reports,
    }


def _render_markdown(report: dict[str, object]) -> str:
    categories = report["categories"]
    metrics = report["metrics"]
    lines = [
        "# M4 Skill Mismatch Report",
        "",
        "Source: owner labels in `m4_postings_labelled_live.csv` and each row's recorded "
        "`full_text_file`. No live HTTP or LLM calls are made.",
        "",
        "The training split is rows 001–013; the held-out split is rows 014–026. "
        "A naming mismatch is a label/prediction pair canonicalized to the same skill. "
        "A vocabulary gap is a labeled skill absent from the current vocabulary; a genuine "
        "miss is a labeled vocabulary skill not extracted; a false positive is an extracted "
        "skill not represented by the row's labels.",
        "",
        "## Split metrics",
        "",
        "| Split | Baseline F1 | After pass F1 | Change | After pass TP / FP / FN |",
        "|---|---:|---:|---:|---:|",
    ]
    for split_name in ("train_001_013", "held_out_014_026"):
        values = metrics[split_name]
        baseline = report["baseline_metrics_before_train_only_pass"][split_name]
        lines.append(
            f"| {split_name} | {baseline['f1']:.1%} | {values['f1']:.1%} | "
            f"{values['f1'] - baseline['f1']:+.1%} | "
            f"{values['tp']} / {values['fp']} / {values['fn']} |"
        )
    lines.extend(["", f"**Split caveat:** {report['split_caveat']}", ""])
    lines.extend(
        [
            "The single vocabulary pass added explicit skill names and aliases observed in "
            "training rows 001–013; it did not use labels from rows 014–026.",
            "",
        ]
    )
    lines.extend(["", "## Mismatch categories", ""])
    lines.extend(
        f"- **{category}:** {count}"
        for category, count in sorted(categories.items())
    )
    lines.extend(["", "## Per-row findings", ""])
    for row in report["rows"]:
        issues = row["issues"]
        lines.append(f"### {row['posting_id']} — {row['company']}: {row['title']}")
        lines.append(f"Split: `{row['split']}`")
        if not issues:
            lines.append("No skill mismatches.")
        else:
            for issue in issues:
                if issue["category"] == "naming":
                    detail = f"{issue['expected']} labeled; extracted as {issue['predicted']}"
                elif issue["category"] == "false positive":
                    detail = issue["predicted"]
                else:
                    detail = issue["expected"]
                lines.append(f"- **{issue['category']}:** {detail}")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    report = evaluate()
    (ROOT / "eval" / "m4_skill_mismatch_report.json").write_text(
        json.dumps(report, indent=2) + "\n",
        encoding="utf-8",
    )
    (ROOT / "eval" / "m4_skill_mismatch_report.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )
    print(json.dumps(report["metrics"], indent=2))
    print(json.dumps(report["categories"], indent=2))


if __name__ == "__main__":
    main()
