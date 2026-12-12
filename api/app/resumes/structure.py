"""Group parsed resume lines into cards and keep the flat lists in step."""

import re

from app.resumes.schemas import EntryKind, ParsedResume, ResumeEntry

_BULLET_START = re.compile(r"^\s*[\-\*•●▪–]\s+")
_TRAILING_DATES = re.compile(
    r"\s*[\(\[]([^()\[\]]*\d{4}[^()\[\]]*|[^()\[\]]*(?:summer|present)[^()\[\]]*)[\)\]]\s*$", re.I
)
_BARE_DATES = re.compile(
    r"\s+((?:[A-Z][a-z]{2,8}\.?\s+)?\d{4}\s*[-–to]+\s*(?:(?:[A-Z][a-z]{2,8}\.?\s+)?\d{4}|present))\s*$",
    re.I,
)
_SECTION_TO_KIND: dict[str, EntryKind] = {
    "experience": "experience",
    "projects": "project",
    "education": "education",
    "certifications": "certification",
}


def is_bullet(raw_line: str) -> bool:
    return bool(_BULLET_START.match(raw_line))


def clean_line(raw_line: str) -> str:
    return re.sub(r"^[\s\-\*•●▪–\d\.\)]+", "", raw_line.strip()).strip()


def split_heading(heading: str) -> tuple[str, str]:
    """Split "Backend Intern, Acme (May 2026 - Jul 2026)" into title and dates."""
    match = _TRAILING_DATES.search(heading) or _BARE_DATES.search(heading)
    if match is None:
        return heading.strip(), ""
    return heading[: match.start()].strip(" ,-"), match.group(1).strip()


def build_entries(section: str, raw_lines: list[str]) -> list[ResumeEntry]:
    """Turn the raw lines of one section into cards (heading line plus its bullets)."""
    kind = _SECTION_TO_KIND[section]
    entries: list[ResumeEntry] = []
    current: ResumeEntry | None = None
    for raw in raw_lines:
        text = clean_line(raw)
        if not text:
            continue
        prose = (
            current is not None
            and kind != "education"
            and (len(text) > 90 or text.endswith("."))
            and split_heading(text)[1] == ""
        )
        if is_bullet(raw) or prose:
            if current is None:
                current = ResumeEntry(kind=kind, title="")
                entries.append(current)
            current.bullets.append(text)
            continue
        title, dates = split_heading(text)
        current = ResumeEntry(kind=kind, title=title, dates=dates)
        entries.append(current)
    return entries


def heading_text(entry: ResumeEntry) -> str:
    """The heading as one line, the way it appeared on the resume."""
    return (
        f"{entry.title} ({entry.dates})"
        if entry.dates and entry.title
        else (entry.title or entry.dates)
    )


def flatten(entries: list[ResumeEntry], kind: EntryKind) -> list[str]:
    lines: list[str] = []
    for entry in entries:
        if entry.kind != kind:
            continue
        heading = heading_text(entry).strip()
        if heading:
            lines.append(heading)
        lines.extend(bullet.strip() for bullet in entry.bullets if bullet.strip())
    return lines


def sync_flat_lists(parsed: ParsedResume) -> ParsedResume:
    """Make the flat lists match the cards (the cards are the source of truth)."""
    return parsed.model_copy(
        update={
            "experience": flatten(parsed.entries, "experience"),
            "projects": flatten(parsed.entries, "project"),
            "education": flatten(parsed.entries, "education"),
            "certifications": flatten(parsed.entries, "certification"),
        }
    )


def _looks_like_heading(line: str) -> bool:
    if _TRAILING_DATES.search(line) or _BARE_DATES.search(line):
        return True
    return len(line) <= 70 and not line.rstrip().endswith(".") and len(line.split()) <= 10


def entries_from_flat(parsed: ParsedResume) -> list[ResumeEntry]:
    """Best-effort cards for resumes saved before cards existed."""
    sections: list[tuple[EntryKind, list[str]]] = [
        ("experience", parsed.experience),
        ("project", parsed.projects),
        ("education", parsed.education),
        ("certification", parsed.certifications),
    ]
    entries: list[ResumeEntry] = []
    for kind, lines in sections:
        current: ResumeEntry | None = None
        for line in lines:
            if kind == "education" or _looks_like_heading(line):
                title, dates = split_heading(line)
                current = ResumeEntry(kind=kind, title=title, dates=dates)
                entries.append(current)
            else:
                if current is None:
                    current = ResumeEntry(kind=kind, title="")
                    entries.append(current)
                current.bullets.append(line)
    return entries


def ensure_entries(parsed: ParsedResume) -> ParsedResume:
    if parsed.entries:
        return parsed
    return parsed.model_copy(update={"entries": entries_from_flat(parsed)})
