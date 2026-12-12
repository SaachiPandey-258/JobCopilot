"""Preference-aware ranking with an explicit strict comparison mode."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from math import fsum, sqrt
from threading import Lock

from fastembed import TextEmbedding

from app.core.config import settings
from app.internships.models import Internship
from app.onboarding.models import UserPreferences
from app.onboarding.vocabulary import normalize_skill

_embedding_lock = Lock()
_embedding_model: TextEmbedding | None = None


@dataclass(frozen=True)
class MatchScore:
    internship: Internship
    score: float
    skill_overlap: float
    embedding_similarity: float
    matched_skills: list[str]
    reasons: list[str]
    matches_preferences: bool = True


def _embed_texts(texts: list[str]) -> list[list[float]]:
    global _embedding_model
    with _embedding_lock:
        if _embedding_model is None:
            _embedding_model = TextEmbedding(model_name=settings.matching_embedding_model)
        return [[float(value) for value in vector] for vector in _embedding_model.embed(texts)]


def _skill_key(skill: str) -> str:
    return normalize_skill(skill).casefold()


def _location_matches(posting: Internship, preferences: UserPreferences) -> bool:
    if preferences.open_to_relocate:
        return True
    location = posting.location.casefold()
    if any(
        chosen.casefold() in location or location in chosen.casefold()
        for chosen in preferences.locations
        if chosen.strip()
    ):
        return True
    if posting.remote and preferences.open_to_remote:
        return True
    return not preferences.locations and preferences.open_to_remote and posting.remote


def _stipend_matches(posting: Internship, preferences: UserPreferences) -> bool:
    if not posting.stipend_disclosed or posting.stipend_inr_month is None:
        return preferences.include_undisclosed_stipend
    return posting.stipend_inr_month >= preferences.min_stipend_inr_month


def _cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right) or not left:
        raise ValueError("Embedding vectors must have the same non-zero length")
    dot = fsum(a * b for a, b in zip(left, right, strict=True))
    left_norm = sqrt(fsum(value * value for value in left))
    right_norm = sqrt(fsum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return max(0.0, min(1.0, dot / (left_norm * right_norm)))


def _profile_text(preferences: UserPreferences) -> str:
    roles = ", ".join(preferences.roles)
    skills = ", ".join(preferences.skills)
    return f"Target roles: {roles}\nPreferred skills: {skills}"


def _posting_text(posting: Internship) -> str:
    return (
        f"Title: {posting.title}\nCompany: {posting.company}\n"
        f"Location: {posting.location}\nSkills: {', '.join(posting.skills)}\n"
        f"Description: {posting.description[:6000]}"
    )


def score_internships(
    postings: list[Internship],
    preferences: UserPreferences,
    embedder: Callable[[list[str]], list[list[float]]] = _embed_texts,
    *,
    strict_preferences: bool = False,
) -> list[MatchScore]:
    eligible = [
        posting
        for posting in postings
        if not strict_preferences
        or (_location_matches(posting, preferences) and _stipend_matches(posting, preferences))
    ]
    if not eligible:
        return []

    if settings.matching_embedding_weight > 0:
        vectors = embedder(
            [_profile_text(preferences), *(_posting_text(posting) for posting in eligible)]
        )
    else:
        # Memory-saving mode for small hosts: rank on skills and preferences only.
        vectors = [[0.0] for _ in range(len(eligible) + 1)]
    if len(vectors) != len(eligible) + 1:
        raise ValueError("Embedding provider returned an unexpected vector count")

    preferred_skills = list(dict.fromkeys(skill for skill in preferences.skills if skill.strip()))
    preferred_keys = {_skill_key(skill) for skill in preferred_skills}
    total_weight = settings.matching_skill_weight + settings.matching_embedding_weight
    results: list[MatchScore] = []

    for index, posting in enumerate(eligible, start=1):
        posting_keys = {_skill_key(skill) for skill in posting.skills}
        matched_skills = [skill for skill in preferred_skills if _skill_key(skill) in posting_keys]
        skill_overlap = (
            len({_skill_key(skill) for skill in matched_skills}) / len(preferred_keys)
            if preferred_keys
            else 0.0
        )
        embedding_similarity = _cosine_similarity(vectors[0], vectors[index])
        score = (
            100
            * (
                settings.matching_skill_weight * skill_overlap
                + settings.matching_embedding_weight * embedding_similarity
            )
            / total_weight
        )

        location_match = _location_matches(posting, preferences)
        stipend_match = _stipend_matches(posting, preferences)
        # Preferences contribute 20% of rank but never hide an otherwise valid internship.
        if not strict_preferences:
            score *= 0.8 + 0.1 * location_match + 0.1 * stipend_match

        if matched_skills:
            reasons = [
                f"Matches {len(matched_skills)} of {len(preferred_skills)} preferred "
                f"skills: {', '.join(matched_skills)}."
            ]
        elif not posting.skills:
            reasons = ["No skills were extracted; this was not treated as a disqualifier."]
        else:
            reasons = [
                "No preferred skills appear in the extracted skills; role and description "
                "similarity still contributes."
            ]
        reasons.append(f"Role and description similarity: {round(embedding_similarity * 100)}%.")
        if posting.remote and preferences.open_to_remote:
            reasons.append("Remote work matches your preferences.")
        elif preferences.open_to_relocate:
            reasons.append("Your relocation preference allows this location.")
        elif location_match:
            reasons.append(f"Location matches your preference: {posting.location}.")
        else:
            reasons.append("Location is outside your saved preferences.")
        if not posting.stipend_disclosed or posting.stipend_inr_month is None:
            reasons.append("Stipend is not stated.")
        elif not stipend_match:
            reasons.append("Stipend is below your saved minimum.")
        else:
            reasons.append(
                f"Disclosed stipend meets your minimum of "
                f"₹{preferences.min_stipend_inr_month:,}/month."
            )

        results.append(
            MatchScore(
                internship=posting,
                score=round(score, 2),
                skill_overlap=round(skill_overlap, 4),
                embedding_similarity=round(embedding_similarity, 4),
                matched_skills=matched_skills,
                reasons=reasons,
                matches_preferences=location_match and stipend_match,
            )
        )

    return sorted(results, key=lambda match: match.score, reverse=True)
