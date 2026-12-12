"""Shared helpers for leakage-safe splits of recorded M4 postings."""

import hashlib
import re
from collections.abc import Mapping, Sequence
from pathlib import Path


def find_duplicate_posting_groups(
    rows: Sequence[Mapping[str, str]],
    root: Path,
) -> list[list[str]]:
    """Find exact duplicate posting bodies after the metadata header."""
    groups: dict[str, list[str]] = {}
    for row in rows:
        text = (root / row["full_text_file"]).read_text(encoding="utf-8")
        body = text.partition("\n\n")[2] or text
        normalized = re.sub(r"\s+", " ", body).strip().casefold()
        body_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        groups.setdefault(body_hash, []).append(row["posting_id"])
    return [posting_ids for posting_ids in groups.values() if len(posting_ids) > 1]


def choose_duplicate_representative(
    posting_ids: Sequence[str],
    training_ids: set[str],
) -> str:
    """Prefer the training-side row for groups that cross the requested split."""
    if not posting_ids:
        raise ValueError("A duplicate group must contain at least one posting")
    return next(
        (posting_id for posting_id in posting_ids if posting_id in training_ids),
        posting_ids[0],
    )
