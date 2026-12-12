"""Turn a parsed resume into short, citable lines and find skills in them.

Only lines from experience, projects, education and the summary are returned. Skills lists
and contact details are never returned, so they cannot appear as supporting evidence.
"""

import hashlib
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from app.llm.redact import EMAIL_RE, URL_RE
from app.onboarding.vocabulary import load_skills_vocabulary

Section = Literal["experience", "projects", "education", "summary"]
SECTION_ORDER: tuple[Section, ...] = ("experience", "projects", "education", "summary")
SUPPORT_MAX_CHARS = 150
MIN_LINE_CHARS = 12
MAX_LINE_CHARS = 300

_LIST_PREFIX = re.compile(
    r"^\s*(?:skills?|technical skills?|technologies|tools|languages|frameworks|"
    r"core competencies)\s*[:\-–]",
    re.IGNORECASE,
)
_BULLET = re.compile(r"^[\-\*•●▪\d.)\s]+")
_SEPARATORS = re.compile(r"[,;|/•]+")


@dataclass(frozen=True)
class ResumeLine:
    id: str
    text: str
    section: Section


def line_id(text: str) -> str:
    return "line-" + hashlib.sha1(text.casefold().encode(), usedforsecurity=False).hexdigest()[:12]


def looks_like_skills_list(text: str) -> bool:
    if _LIST_PREFIX.match(text):
        return True
    parts = [part.strip() for part in _SEPARATORS.split(text) if part.strip()]
    if len(parts) < 4:
        return False
    words = sum(len(part.split()) for part in parts)
    return words / len(parts) <= 2.5


_PHONE_LIKE = re.compile(r"\+?\d[\d\s().-]{8,}\d")


def has_contact_details(text: str) -> bool:
    if EMAIL_RE.search(text) or URL_RE.search(text):
        return True
    # A year range such as "2023-2027" has 8 digits; a phone number has at least 10.
    return any(
        sum(char.isdigit() for char in match.group()) >= 10 for match in _PHONE_LIKE.finditer(text)
    )


def _pieces(entry: str) -> list[str]:
    out: list[str] = []
    for chunk in re.split(r"[\r\n•]+", entry):
        chunk = _BULLET.sub("", chunk).strip()
        if not chunk:
            continue
        if len(chunk) > MAX_LINE_CHARS:
            out.extend(
                piece.strip() for piece in re.split(r"(?<=[.!?])\s+", chunk) if piece.strip()
            )
        else:
            out.append(chunk)
    return out


def extract_lines(parsed: dict[str, object]) -> list[ResumeLine]:
    """Return unique, usable resume lines in section order."""
    lines: list[ResumeLine] = []
    seen: set[str] = set()
    for section in SECTION_ORDER:
        raw = parsed.get(section)
        entries = [raw] if isinstance(raw, str) else raw if isinstance(raw, list) else []
        for entry in entries:
            if not isinstance(entry, str):
                continue
            for piece in _pieces(entry):
                text = piece[:MAX_LINE_CHARS]
                key = text.casefold()
                if (
                    len(text) < MIN_LINE_CHARS
                    or key in seen
                    or looks_like_skills_list(text)
                    or has_contact_details(text)
                ):
                    continue
                seen.add(key)
                lines.append(ResumeLine(id=line_id(text), text=text, section=section))
    return lines


def listed_skills(parsed: dict[str, object]) -> list[str]:
    raw = parsed.get("skills")
    return [item.strip() for item in raw if isinstance(item, str)] if isinstance(raw, list) else []


def shorten(text: str, limit: int = SUPPORT_MAX_CHARS) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    boundary = cut.rfind(" ")
    if boundary > limit // 2:
        cut = cut[:boundary]
    return cut.rstrip(" ,;:.-") + "…"


@lru_cache(maxsize=1)
def _skill_patterns() -> dict[str, re.Pattern[str]]:
    patterns: dict[str, re.Pattern[str]] = {}
    for entry in load_skills_vocabulary():
        parts: list[str] = []
        for candidate in [entry["name"], *entry["aliases"]]:
            cleaned = candidate.strip()
            if len(cleaned) < 2:
                continue
            body = rf"(?<![A-Za-z0-9]){re.escape(cleaned)}(?![A-Za-z0-9])"
            # Two-letter names ("Go", "py") are matched case-sensitively so ordinary words
            # such as "go" do not count as a skill.
            parts.append(body if len(cleaned) > 2 else f"(?-i:{body})")
        if parts:
            patterns[entry["name"]] = re.compile("|".join(parts), re.IGNORECASE)
    return patterns


def skill_pattern(skill: str) -> re.Pattern[str]:
    known = _skill_patterns().get(skill)
    if known is not None:
        return known
    return re.compile(rf"(?<![A-Za-z0-9]){re.escape(skill.strip())}(?![A-Za-z0-9])", re.IGNORECASE)


def skills_in_text(text: str) -> list[str]:
    return [name for name, pattern in _skill_patterns().items() if pattern.search(text)]
