"""Section-preserving source chunking for postings and reviewed resume evidence."""

import hashlib
import re
from dataclasses import dataclass

from app.internships.models import Internship
from app.resumes.models import EvidenceItem

CHUNK_SIZE = 1200
CHUNK_OVERLAP = 150


@dataclass(frozen=True)
class SourceChunk:
    section_label: str
    chunk_index: int
    text: str

    @property
    def content_hash(self) -> str:
        normalized = f"{self.section_label}\n{self.chunk_index}\n{self.text}"
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _split_text(value: str) -> list[str]:
    text = re.sub(r"\s+", " ", value).strip()
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))
        if end < len(text):
            boundary = text.rfind(" ", start + CHUNK_SIZE // 2, end)
            if boundary > start:
                end = boundary
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(start + 1, end - CHUNK_OVERLAP)
    return chunks


def _source_chunks(sections: list[tuple[str, str]]) -> list[SourceChunk]:
    chunks: list[SourceChunk] = []
    for label, text in sections:
        for index, chunk in enumerate(_split_text(text)):
            chunks.append(SourceChunk(label, index, chunk))
    return chunks


def chunk_posting(posting: Internship) -> list[SourceChunk]:
    """Split posting content into labeled role, requirement, skill, and description chunks."""
    sections = [
        (
            "Role",
            f"{posting.title} at {posting.company}. Location: {posting.location}.",
        ),
        *[("Requirement", requirement) for requirement in posting.requirements],
        *[("Skill", skill) for skill in posting.skills],
        ("Job description", posting.description),
    ]
    return _source_chunks(sections)


def chunk_resume_evidence(items: list[EvidenceItem]) -> list[tuple[EvidenceItem, SourceChunk]]:
    """Keep resume evidence kinds/titles attached to each chunk for citations."""
    chunks: list[tuple[EvidenceItem, SourceChunk]] = []
    for item in items:
        label = f"{item.kind.title()}: {item.title}"
        for index, chunk in enumerate(_split_text(item.text)):
            chunks.append((item, SourceChunk(label, index, chunk)))
    return chunks
