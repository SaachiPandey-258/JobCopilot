"""Deterministic "Check my resume": requirement rows, score, breakdown and suggestions.

Pure functions only: no database, no network, no model calls. The same posting, resume and
preferences always give the same answer, which is what makes the result cacheable and testable.
Resume text is only ever compared with the posting here. It is never logged.
"""

import hashlib
import re
from dataclasses import dataclass, field

from app.fit.resume_lines import (
    SECTION_ORDER,
    ResumeLine,
    extract_lines,
    listed_skills,
    shorten,
    skill_pattern,
    skills_in_text,
)
from app.fit.rubric import Components, score_from_components
from app.fit.schemas import BreakdownRow, RequirementRow, Tier
from app.onboarding.vocabulary import normalize_skills

MAX_SKILL_ROWS = 12
MAX_SENTENCE_ROWS = 4
MAX_SENTENCE_CHARS = 120
MAX_SUGGESTIONS = 5
ADD_ONLY_IF_TRUE = "Add this only if you genuinely have it."
DISCLAIMER = (
    "This is an estimate from the wording of the posting and your resume. "
    "It is not an ATS score and not a prediction of the result."
)

_MARKERS = re.compile(
    r"(?P<preferred>preferred(?:\s+(?:qualifications|skills|requirements))?|"
    r"nice[- ]to[- ]have|good[- ]to[- ]have|bonus(?:\s+points)?|(?:is\s+)?a\s+plus|"
    r"desirable|ideally|optional)"
    r"|(?P<required>requirements?|required|must|qualifications|what\s+you(?:'|’)ll\s+need|"
    r"you\s+(?:have|bring)|responsibilit\w+)",
    re.IGNORECASE,
)
_SKIP_SENTENCE = re.compile(
    r"https?://|\b(?:months?|weeks?|commit\w*|available|availability|notice|stipend|"
    r"salary|visa|authori[sz]ation|relocat\w*|full[- ]time|part[- ]time|pursuing|enrolled|"
    r"student|undergraduate|graduate|bachelor\w*|master\w*|degree|b\.?tech|m\.?tech)\b"
    r"|^(?:company|title|location)\s*:",
    re.IGNORECASE,
)
_STOPWORD_TEXT = (
    "about above also and any are been being can could each for from have has into "
    "must need other our over should such than that the their them then these they "
    "this those through using very want well were what when where which while will "
    "with would your you able ability strong good great skills skill knowledge "
    "understanding experience experiences preferred required requirement requirements "
    "candidate candidates currently working work team teams like related relevant "
    "familiarity excellent"
)
_STOPWORDS = frozenset(_STOPWORD_TEXT.split())
_YEAR_PATTERNS = (
    re.compile(
        r"(?:class\s+of|batch\s+of|graduat\w+|passing\s+out|pass[- ]out)[^.\n]{0,40}?"
        r"(20\d{2})(?:\s*(?:,|/|&|or|and)\s*(20\d{2}))?",
        re.IGNORECASE,
    ),
    re.compile(
        r"(20\d{2})(?:\s*(?:,|/|&|or|and)\s*(20\d{2}))?"
        r"\s+(?:graduates?|grads?|batch|pass[- ]?outs?)",
        re.IGNORECASE,
    ),
)


@dataclass(frozen=True)
class PostingInput:
    title: str
    company: str
    location: str
    description: str
    skills: list[str]
    requirements: list[str]
    remote: bool


@dataclass(frozen=True)
class ResumeInput:
    parsed: dict[str, object]
    raw_text: str = ""


@dataclass(frozen=True)
class PreferencesInput:
    locations: list[str] = field(default_factory=list)
    open_to_remote: bool = True
    open_to_relocate: bool = False
    graduation_year: int | None = None


@dataclass(frozen=True)
class CheckResult:
    score: float | None
    summary: str
    breakdown: list[BreakdownRow]
    requirements: list[RequirementRow]
    flagged: list[tuple[str, str]]
    suggestions: list[str]
    # Covered requirements with the full resume line behind them, for the short note.
    support_lines: list[tuple[str, ResumeLine]] = field(default_factory=list)


@dataclass
class _Row:
    key: str
    label: str
    tier: Tier
    kind: str  # "skill" | "sentence" | "eligibility"
    skill: str | None = None
    passed: bool = False
    line: ResumeLine | None = None
    strength: float = 0.0
    list_only: bool = False


def requirement_key(kind: str, label: str) -> str:
    digest = hashlib.sha1(f"{kind}:{label.casefold()}".encode(), usedforsecurity=False)
    return digest.hexdigest()[:12]


def _tier_at(description: str, start: int) -> Tier:
    window = description[max(0, start - 180) : start]
    last: str | None = None
    for match in _MARKERS.finditer(window):
        last = "preferred" if match.group("preferred") else "required"
    return "preferred" if last == "preferred" else "required"


def skill_tier(description: str, skill: str) -> Tier:
    """A skill is a nice-to-have only when every mention sits under a nice-to-have cue."""
    hits = list(skill_pattern(skill).finditer(description))
    if not hits:
        return "required"
    every_hit_preferred = all(_tier_at(description, hit.start()) == "preferred" for hit in hits)
    return "preferred" if every_hit_preferred else "required"


def _content_words(text: str) -> set[str]:
    words = set()
    for word in re.findall(r"[a-z][a-z+#.]{3,}", text.casefold()):
        word = word.strip(".")
        if word in _STOPWORDS:
            continue
        for suffix in ("ing", "ed", "es", "s"):
            if word.endswith(suffix) and len(word) - len(suffix) >= 4:
                word = word[: -len(suffix)]
                break
        words.add(word)
    return words


def _eligibility_rows(posting: PostingInput, prefs: PreferencesInput | None) -> list[_Row]:
    if prefs is None:
        return []
    rows: list[_Row] = []
    location = posting.location.strip()
    has_location = location and location.casefold() != "location not disclosed"
    if has_location and (prefs.locations or prefs.open_to_relocate or prefs.open_to_remote):
        wanted = [place.casefold() for place in prefs.locations if place.strip()]
        here = location.casefold()
        local = any(place in here or here in place for place in wanted)
        remote_ok = posting.remote and prefs.open_to_remote
        label = f"Role location: {location}"
        rows.append(
            _Row(
                key=requirement_key("eligibility", label),
                label=label,
                tier="eligibility",
                kind="eligibility",
                passed=local or remote_ok or prefs.open_to_relocate,
            )
        )
    years: set[int] = set()
    for pattern in _YEAR_PATTERNS:
        for match in pattern.finditer(posting.description):
            years.update(int(group) for group in match.groups() if group)
    if years and prefs.graduation_year is not None:
        label = "Graduating in " + " or ".join(str(year) for year in sorted(years))
        rows.append(
            _Row(
                key=requirement_key("eligibility", label),
                label=label,
                tier="eligibility",
                kind="eligibility",
                passed=prefs.graduation_year in years,
            )
        )
    return rows


def _build_rows(posting: PostingInput) -> list[_Row]:
    rows: list[_Row] = []
    seen: set[str] = set()
    skills = normalize_skills(list(posting.skills))
    ordered = sorted(
        skills, key=lambda name: (skill_tier(posting.description, name) == "preferred",)
    )
    for skill in ordered[:MAX_SKILL_ROWS]:
        if skill.casefold() in seen:
            continue
        seen.add(skill.casefold())
        rows.append(
            _Row(
                key=requirement_key("skill", skill),
                label=skill,
                tier=skill_tier(posting.description, skill),
                kind="skill",
                skill=skill,
            )
        )
    sentences = 0
    for text in posting.requirements:
        cleaned = " ".join(text.split())
        if (
            not cleaned
            or len(cleaned) > MAX_SENTENCE_CHARS
            or _SKIP_SENTENCE.search(cleaned)
            or skills_in_text(cleaned)
            or cleaned.casefold() in seen
            or len(_content_words(cleaned)) < 2
        ):
            continue
        seen.add(cleaned.casefold())
        marker = _MARKERS.search(cleaned)
        tier: Tier = "preferred" if marker and marker.group("preferred") else "required"
        rows.append(
            _Row(
                key=requirement_key("sentence", cleaned),
                label=cleaned.rstrip(".") + ".",
                tier=tier,
                kind="sentence",
            )
        )
        sentences += 1
        if sentences >= MAX_SENTENCE_ROWS:
            break
    return rows


def _line_rank(line: ResumeLine) -> tuple[int, int, int]:
    has_number = 0 if re.search(r"\d", line.text) else 1
    return (SECTION_ORDER.index(line.section), has_number, len(line.text))


def _line_strength(line: ResumeLine) -> float:
    if line.section in ("experience", "projects"):
        return 1.0 if re.search(r"\d", line.text) or len(line.text) >= 40 else 0.75
    return 0.5


def _assess_resume_rows(rows: list[_Row], lines: list[ResumeLine], listed: set[str]) -> None:
    used: set[str] = set()
    all_words = set().union(*(_content_words(line.text) for line in lines)) if lines else set()
    for row in sorted(rows, key=lambda item: item.tier == "preferred"):
        if row.kind == "eligibility":
            continue
        if row.kind == "skill" and row.skill:
            pattern = skill_pattern(row.skill)
            matches = [line for line in lines if pattern.search(line.text)]
            fresh = sorted((line for line in matches if line.id not in used), key=_line_rank)
            in_list = row.skill.casefold() in listed
            if matches:
                row.passed = True
                row.strength = _line_strength(min(matches, key=_line_rank))
                if fresh:
                    row.line = fresh[0]
                    used.add(fresh[0].id)
            elif in_list:
                row.passed = True
                row.strength = 0.25
                row.list_only = True
        else:
            wanted = _content_words(row.label)
            if len(wanted) < 2:
                continue
            scored = sorted(
                (
                    (len(wanted & _content_words(line.text)), line)
                    for line in lines
                    if len(wanted & _content_words(line.text)) >= 2
                ),
                key=lambda pair: (-pair[0], _line_rank(pair[1])),
            )
            if len(wanted & all_words) / len(wanted) >= 0.6 and scored:
                row.passed = True
                best = scored[0][1]
                row.strength = _line_strength(best)
                if best.id not in used:
                    row.line = best
                    used.add(best.id)


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _suggestions(rows: list[_Row]) -> list[str]:
    """At most five plain suggestions. None of them claims experience the resume lacks."""
    missing_skills = [
        r.label for r in rows if r.tier == "required" and r.kind == "skill" and not r.passed
    ]
    missing_text = [
        r for r in rows if r.tier == "required" and r.kind == "sentence" and not r.passed
    ]
    missing_nice = [r.label for r in rows if r.tier == "preferred" and not r.passed]
    list_only = [r.label for r in rows if r.list_only]
    eligibility_gaps = [r for r in rows if r.kind == "eligibility" and not r.passed]
    out: list[str] = []
    if missing_skills:
        out.append(
            f"The posting asks for {_join(missing_skills[:4])}. If you have used "
            f"{'it' if len(missing_skills[:4]) == 1 else 'any of them'}, add a bullet "
            f"showing where. {ADD_ONLY_IF_TRUE}"
        )
    for row in missing_text[:1]:
        out.append(
            f"The posting asks: {row.label} If it applies to you, make it clear on "
            f"your resume. {ADD_ONLY_IF_TRUE}"
        )
    for row in eligibility_gaps[:1]:
        out.append(f"Check this before you apply. {row.label} is the posting's requirement.")
    if list_only:
        out.append(
            f"{_join(list_only[:3])} {'is' if len(list_only[:3]) == 1 else 'are'} only in your "
            f"skills list. A bullet showing how you used "
            f"{'it' if len(list_only[:3]) == 1 else 'them'} would be stronger. "
            f"{ADD_ONLY_IF_TRUE}"
        )
    if missing_nice:
        out.append(f"Nice to have here: {_join(missing_nice[:3])}. {ADD_ONLY_IF_TRUE}")
    return list(dict.fromkeys(out))[:MAX_SUGGESTIONS]


def _fraction(rows: list[_Row]) -> float | None:
    return sum(1 for r in rows if r.passed) / len(rows) if rows else None


def _count(rows: list[_Row]) -> str:
    return f"{sum(1 for r in rows if r.passed)} of {len(rows)} covered"


def check_resume(
    posting: PostingInput,
    resume: ResumeInput,
    prefs: PreferencesInput | None = None,
    flagged_keys: frozenset[str] = frozenset(),
) -> CheckResult:
    """Score one resume against one posting using the documented rubric."""
    all_rows = [*_build_rows(posting), *_eligibility_rows(posting, prefs)]
    flagged = [(r.key, r.label) for r in all_rows if r.key in flagged_keys]
    rows = [r for r in all_rows if r.key not in flagged_keys]

    lines = extract_lines(resume.parsed)
    listed = {name.casefold() for name in normalize_skills(listed_skills(resume.parsed))}
    _assess_resume_rows(rows, lines, listed)

    required = [r for r in rows if r.tier == "required" and r.kind != "eligibility"]
    preferred = [r for r in rows if r.tier == "preferred"]
    eligibility = [r for r in rows if r.kind == "eligibility"]
    measured = [r for r in [*required, *preferred]]
    covered = [r for r in measured if r.passed]
    evidence = (
        (sum(r.strength for r in covered) / len(covered) if covered else 0.0) if measured else None
    )
    components = Components(
        required=_fraction(required),
        preferred=_fraction(preferred),
        eligibility=_fraction(eligibility),
        evidence=evidence,
    )
    score = score_from_components(components) if measured else None

    breakdown: list[BreakdownRow] = []
    if required:
        breakdown.append(BreakdownRow(label="Required skills", detail=_count(required)))
    if preferred:
        breakdown.append(BreakdownRow(label="Nice-to-have skills", detail=_count(preferred)))
    if eligibility:
        breakdown.append(BreakdownRow(label="Eligibility", detail=_count(eligibility)))
    if evidence is not None:
        quality = "Strong" if evidence >= 0.75 else "Fair" if evidence >= 0.45 else "Light"
        breakdown.append(BreakdownRow(label="Examples on your resume", detail=quality))

    if score is None:
        summary = (
            "We could not find specific requirements in this posting, so there is nothing to score."
        )
    elif score >= 4:
        summary = "Your resume covers most of what this posting asks for."
    elif score >= 2.5:
        summary = "Your resume covers part of what this posting asks for."
    else:
        summary = "Your resume covers little of what this posting asks for."

    ordered = sorted(rows, key=lambda r: ("required", "preferred", "eligibility").index(r.tier))
    support_lines = [(r.label, r.line) for r in ordered if r.line is not None and r.passed]
    return CheckResult(
        score=score,
        summary=summary,
        breakdown=breakdown,
        requirements=[
            RequirementRow(
                key=r.key,
                label=r.label,
                tier=r.tier,
                status="covered" if r.passed else "missing",
                support=shorten(r.line.text) if r.line else None,
            )
            for r in ordered
        ],
        flagged=flagged,
        suggestions=_suggestions(rows),
        support_lines=support_lines,
    )


def candidate_keys(posting: PostingInput, prefs: PreferencesInput | None) -> dict[str, str]:
    """Every requirement key this posting can produce, so feedback cannot name junk."""
    return {r.key: r.label for r in [*_build_rows(posting), *_eligibility_rows(posting, prefs)]}
