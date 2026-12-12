"""Score recorded drafting examples without network or provider access."""

import json
import sys
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parent
FIXTURES_PATH = ROOT / "m8_evaluation_fixtures.json"
REPORT_PATH = ROOT / "m8_report.json"
REPORT_MD_PATH = ROOT / "M8_REPORT.md"


def main() -> None:
    sys.path.insert(0, str(ROOT.parent / "api"))
    from app.agent.evaluation import evaluate_recorded_cases

    fixture_data = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))
    if not isinstance(fixture_data, list):
        raise ValueError("M8 evaluation fixtures must be a JSON array")
    report = evaluate_recorded_cases(cast(list[dict[str, object]], fixture_data))
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown = "\n".join(
        [
            "# M8 Drafting Evaluation",
            "",
            "Recorded, synthetic fixtures only; this is a verifier/fallback sanity check, "
            "not a real-user quality estimate.",
            "",
            f"- Successful postings evaluated: {report['postings_evaluated']}",
            f"- Failed calls excluded: {report['failed_calls_excluded']}",
            f"- Claims scored: {report['claims_scored']}",
            f"- Unsupported-claim rate: {report['unsupported_claim_rate']:.1%}",
            f"- Evidence requirement coverage: {report['requirements_with_evidence']}/"
            f"{report['requirements_total']} "
            f"({report['requirement_coverage']:.1%})",
            "",
            "The sample is small and synthetic. It cannot establish drafting accuracy, "
            "retrieval quality, or user-perceived usefulness on real internships and resumes.",
            "",
        ]
    )
    REPORT_MD_PATH.write_text(markdown, encoding="utf-8")
    print(markdown)


if __name__ == "__main__":
    main()
