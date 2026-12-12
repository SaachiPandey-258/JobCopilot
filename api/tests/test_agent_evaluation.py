"""Tests that M8 evaluation excludes failed calls and checks grounded outputs."""

import json
from pathlib import Path
from typing import cast

from app.agent.evaluation import evaluate_recorded_cases


def test_recorded_m8_evaluation_excludes_failed_calls() -> None:
    fixtures_path = Path(__file__).resolve().parents[2] / "eval" / "m8_evaluation_fixtures.json"
    fixtures = json.loads(fixtures_path.read_text(encoding="utf-8"))

    report = evaluate_recorded_cases(cast(list[dict[str, object]], fixtures))

    assert report["postings_evaluated"] == 10
    assert report["failed_calls_excluded"] == 1
    assert report["claims_scored"] == 10
    assert report["unsupported_claims"] == 1
    assert report["unsupported_claim_rate"] == 0.1
    assert report["requirement_coverage"] == 1.0
