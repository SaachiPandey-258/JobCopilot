"""Evaluation helpers for recorded, non-live drafting cases."""

from typing import cast

from app.agent.schemas import DraftClaim, DraftEvidenceSource
from app.agent.verification import filter_grounded_claims


def evaluate_recorded_cases(cases: list[dict[str, object]]) -> dict[str, int | float]:
    evaluated = 0
    failed_calls_excluded = 0
    claims_scored = 0
    unsupported_claims = 0
    requirement_count = 0
    covered_requirements = 0

    for case in cases:
        if case.get("status") != "success":
            failed_calls_excluded += 1
            continue
        requirements_value = case.get("requirements")
        evidence_value = case.get("evidence")
        claims_value = case.get("fit_claims")
        if not isinstance(requirements_value, list):
            raise ValueError("Successful evaluation cases must include requirements")
        if not isinstance(evidence_value, list) or not isinstance(claims_value, list):
            raise ValueError("Successful evaluation cases must include evidence and claims")
        if not all(isinstance(item, str) for item in requirements_value):
            raise ValueError("Evaluation requirements must be strings")
        if not all(isinstance(item, dict) for item in evidence_value):
            raise ValueError("Evaluation evidence entries must be objects")
        if not all(isinstance(item, dict) for item in claims_value):
            raise ValueError("Evaluation claims must be objects")

        requirements = set(cast(list[str], requirements_value))
        evidence = [
            DraftEvidenceSource.model_validate(item)
            for item in cast(list[dict[str, object]], evidence_value)
        ]
        claims = [
            DraftClaim.model_validate(item)
            for item in cast(list[dict[str, object]], claims_value)
        ]
        _accepted, flagged = filter_grounded_claims(
            claims,
            evidence=evidence,
            requirements=requirements,
            require_requirement=True,
        )
        evaluated += 1
        claims_scored += len(claims)
        unsupported_claims += len(flagged)
        requirement_count += len(requirements)
        covered_requirements += len(
            {
                item.requirement
                for item in evidence
                if item.requirement in requirements
            }
        )

    return {
        "postings_evaluated": evaluated,
        "failed_calls_excluded": failed_calls_excluded,
        "claims_scored": claims_scored,
        "unsupported_claims": unsupported_claims,
        "unsupported_claim_rate": (
            unsupported_claims / claims_scored if claims_scored else 0.0
        ),
        "requirements_total": requirement_count,
        "requirements_with_evidence": covered_requirements,
        "requirement_coverage": (
            covered_requirements / requirement_count if requirement_count else 0.0
        ),
    }
