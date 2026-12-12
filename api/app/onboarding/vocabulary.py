"""Seeded skills vocabulary, alias normalization, and role taxonomy."""

import json
from functools import lru_cache
from pathlib import Path
from typing import TypedDict


class SkillEntry(TypedDict):
    """Canonical skill and its known aliases."""

    name: str
    aliases: list[str]


def _find_seed_dir() -> Path:
    candidates = [
        Path(__file__).resolve().parents[3] / "data" / "seed",
        Path("/app/data/seed"),
    ]
    for path in candidates:
        if path.is_dir():
            return path
    raise FileNotFoundError("Could not locate data/seed directory")


@lru_cache(maxsize=1)
def load_skills_vocabulary() -> list[SkillEntry]:
    """Load seeded skills vocabulary from JSON."""
    raw = json.loads((_find_seed_dir() / "skills_vocabulary.json").read_text(encoding="utf-8"))
    return [
        SkillEntry(name=str(item["name"]), aliases=list(item.get("aliases", [])))
        for item in raw
    ]


@lru_cache(maxsize=1)
def load_role_taxonomy() -> list[str]:
    """Load seeded role taxonomy from JSON."""
    raw = json.loads((_find_seed_dir() / "role_taxonomy.json").read_text(encoding="utf-8"))
    return [str(r) for r in raw]


@lru_cache(maxsize=1)
def load_locations() -> list[str]:
    """Load suggested locations from JSON."""
    raw = json.loads((_find_seed_dir() / "locations.json").read_text(encoding="utf-8"))
    return [str(loc) for loc in raw]


@lru_cache(maxsize=1)
def _alias_map() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for entry in load_skills_vocabulary():
        canonical = entry["name"]
        mapping[canonical.lower()] = canonical
        for alias in entry["aliases"]:
            mapping[alias.strip().lower()] = canonical
    return mapping


def normalize_skill(raw_skill: str) -> str:
    """Map a skill or known alias (e.g. 'JS') to its canonical name, or keep custom skill."""
    cleaned = " ".join(raw_skill.strip().split())
    if not cleaned:
        return ""
    return _alias_map().get(cleaned.lower(), cleaned)


def normalize_skills(raw_skills: list[str]) -> list[str]:
    """Normalize and deduplicate a list of skills, preserving order."""
    seen: set[str] = set()
    result: list[str] = []
    for raw in raw_skills:
        normalized = normalize_skill(raw)
        if not normalized:
            continue
        key = normalized.lower()
        if key not in seen:
            seen.add(key)
            result.append(normalized)
    return result


def validate_roles(roles: list[str]) -> list[str]:
    """Validate and deduplicate roles against the role taxonomy."""
    allowed = {r.lower(): r for r in load_role_taxonomy()}
    seen: set[str] = set()
    result: list[str] = []
    for role in roles:
        cleaned = role.strip()
        canonical = allowed.get(cleaned.lower())
        if canonical is None:
            raise ValueError(f"Unknown role: {role}")
        if canonical not in seen:
            seen.add(canonical)
            result.append(canonical)
    return result
