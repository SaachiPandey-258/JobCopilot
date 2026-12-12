"""Deterministic citation checks for generated or user-edited draft claims."""

import re
import unicodedata

from app.agent.schemas import DraftClaim, DraftEvidenceSource, FlaggedClaim


def _normalize_excerpt(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"\s+", " ", normalized).strip()


def verify_claim(
    claim: DraftClaim,
    *,
    evidence_by_id: dict[str, DraftEvidenceSource],
    requirements: set[str],
    require_requirement: bool,
) -> str | None:
    """Return a reason when the claim lacks a retrieved, exact supporting excerpt."""
    if require_requirement and claim.requirement is None:
        return "Fit claims must name a posting requirement."
    if claim.requirement is not None and claim.requirement not in requirements:
        return "The requirement is not present in the selected posting."

    cited_sources = [evidence_by_id.get(source_id) for source_id in claim.source_chunk_ids]
    if any(source is None for source in cited_sources):
        return "A source citation was not retrieved for this draft."

    excerpt = _normalize_excerpt(claim.text)
    if not any(
        excerpt in _normalize_excerpt(source.text)
        for source in cited_sources
        if source is not None
    ):
        return "Claim text must be an exact excerpt from a cited retrieved chunk."
    return None


def filter_grounded_claims(
    claims: list[DraftClaim],
    *,
    evidence: list[DraftEvidenceSource],
    requirements: set[str],
    require_requirement: bool,
) -> tuple[list[DraftClaim], list[FlaggedClaim]]:
    evidence_by_id = {source.source_chunk_id: source for source in evidence}
    accepted: list[DraftClaim] = []
    flagged: list[FlaggedClaim] = []
    for claim in claims:
        reason = verify_claim(
            claim,
            evidence_by_id=evidence_by_id,
            requirements=requirements,
            require_requirement=require_requirement,
        )
        if reason is None:
            accepted.append(claim)
        else:
            flagged.append(FlaggedClaim(text=claim.text, reason=reason))
    return accepted, flagged


def deterministic_fallback(
    evidence: list[DraftEvidenceSource],
    *,
    limit: int = 3,
) -> tuple[list[DraftClaim], list[DraftClaim]]:
    """Build short excerpt-only claims from retrieved evidence, without an LLM."""
    fit_claims: list[DraftClaim] = []
    emphasis: list[DraftClaim] = []
    seen: set[str] = set()
    for source in sorted(evidence, key=lambda item: (-item.score, item.source_chunk_id)):
        excerpt = source.text.strip()
        if not excerpt or excerpt.casefold() in seen:
            continue
        seen.add(excerpt.casefold())
        claim = DraftClaim(
            requirement=source.requirement,
            text=excerpt[:350],
            source_chunk_ids=[source.source_chunk_id],
        )
        fit_claims.append(claim)
        emphasis.append(claim)
        if len(fit_claims) >= limit:
            break
    return fit_claims, emphasis
