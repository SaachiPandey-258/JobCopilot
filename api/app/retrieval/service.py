"""Local embedding, chunk indexing, and Postgres-backed evidence ranking."""

import asyncio
import hashlib
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from math import fsum, sqrt
from typing import cast

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.internships.models import Internship
from app.matching.scoring import _embed_texts
from app.resumes.models import EvidenceItem, Resume
from app.retrieval.chunking import SourceChunk, chunk_posting, chunk_resume_evidence
from app.retrieval.models import RetrievalChunk

EMBEDDING_DIMENSIONS = 384
RRF_CONSTANT = 60


@dataclass(frozen=True)
class RankedChunk:
    chunk: RetrievalChunk
    score: float


def embed_texts(texts: list[str]) -> list[list[float]]:
    vectors = _embed_texts(texts)
    if any(len(vector) != EMBEDDING_DIMENSIONS for vector in vectors):
        raise ValueError(
            f"Retrieval embeddings must have {EMBEDDING_DIMENSIONS} dimensions"
        )
    return vectors


def _chunk_hash(source_type: str, source_id: str, chunk: SourceChunk) -> str:
    return hashlib.sha256(
        f"{source_type}\n{source_id}\n{settings.matching_embedding_model}\n"
        f"{chunk.content_hash}".encode()
    ).hexdigest()


async def _create_index_rows(
    db: AsyncSession,
    *,
    source_type: str,
    source_id: str,
    user_id: str | None,
    internship_id: str | None,
    resume_id: str | None,
    evidence_item_id: str | None,
    chunks: list[SourceChunk],
    prior_rows: Sequence[RetrievalChunk],
) -> list[RetrievalChunk]:
    hashes = [
        _chunk_hash(source_type, source_id, chunk)
        for chunk in chunks
    ]
    if sorted(row.content_hash for row in prior_rows) == sorted(hashes):
        return list(prior_rows)
    for row in prior_rows:
        await db.delete(row)
    if not chunks:
        return []

    vectors = await asyncio.to_thread(
        embed_texts,
        [f"{chunk.section_label}\n{chunk.text}" for chunk in chunks],
    )
    if len(vectors) != len(chunks):
        raise ValueError("Embedding provider returned an unexpected vector count")
    indexed = [
        RetrievalChunk(
            id=str(uuid.uuid4()),
            source_type=source_type,
            user_id=user_id,
            internship_id=internship_id,
            resume_id=resume_id,
            evidence_item_id=evidence_item_id,
            section_label=chunk.section_label,
            chunk_index=chunk.chunk_index,
            text=chunk.text,
            content_hash=content_hash,
            embedding=vector,
            search_vector=None,
        )
        for chunk, content_hash, vector in zip(chunks, hashes, vectors, strict=True)
    ]
    db.add_all(indexed)
    await db.flush()
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(
            update(RetrievalChunk)
            .where(RetrievalChunk.id.in_([row.id for row in indexed]))
            .values(search_vector=func.to_tsvector("english", RetrievalChunk.text))
        )
    else:
        for row in indexed:
            row.search_vector = row.text
    await db.flush()
    return indexed


async def ensure_posting_index(
    db: AsyncSession,
    posting: Internship,
) -> list[RetrievalChunk]:
    """Create/update public job chunks, including requirement and skill sections."""
    existing = (
        await db.execute(
            select(RetrievalChunk)
            .where(
                RetrievalChunk.source_type == "posting",
                RetrievalChunk.internship_id == posting.id,
            )
            .order_by(RetrievalChunk.section_label, RetrievalChunk.chunk_index)
        )
    ).scalars().all()
    return await _create_index_rows(
        db,
        source_type="posting",
        source_id=posting.id,
        user_id=None,
        internship_id=posting.id,
        resume_id=None,
        evidence_item_id=None,
        chunks=chunk_posting(posting),
        prior_rows=existing,
    )


async def ensure_resume_index(
    db: AsyncSession,
    *,
    user_id: str,
    resume_id: str,
) -> list[RetrievalChunk]:
    """Index only reviewed evidence owned by the authenticated user."""
    reviewed_resume_id = (
        await db.execute(
            select(Resume.id).where(
                Resume.id == resume_id,
                Resume.user_id == user_id,
                Resume.status == "reviewed",
            )
        )
    ).scalar_one_or_none()
    if reviewed_resume_id is None:
        raise ValueError("Resume retrieval requires a reviewed resume owned by the user")

    evidence = (
        await db.execute(
            select(EvidenceItem)
            .where(
                EvidenceItem.user_id == user_id,
                EvidenceItem.resume_id == resume_id,
            )
            .order_by(EvidenceItem.id)
        )
    ).scalars().all()
    indexed: list[RetrievalChunk] = []
    for item in evidence:
        item_chunks = [
            chunk
            for source_item, chunk in chunk_resume_evidence([item])
            if source_item.id == item.id
        ]
        existing = (
            await db.execute(
                select(RetrievalChunk)
                .where(
                    RetrievalChunk.source_type == "resume",
                    RetrievalChunk.evidence_item_id == item.id,
                )
                .order_by(RetrievalChunk.chunk_index)
            )
        ).scalars().all()
        indexed.extend(
            await _create_index_rows(
                db,
                source_type="resume",
                source_id=item.id,
                user_id=user_id,
                internship_id=None,
                resume_id=resume_id,
                evidence_item_id=item.id,
                chunks=item_chunks,
                prior_rows=existing,
            )
        )
    return indexed


def _cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right) or not left:
        raise ValueError("Embedding vectors must have the same non-zero length")
    dot = fsum(a * b for a, b in zip(left, right, strict=True))
    left_norm = sqrt(fsum(value * value for value in left))
    right_norm = sqrt(fsum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return max(0.0, min(1.0, dot / (left_norm * right_norm)))


def _keyword_score(query: str, text: str) -> float:
    terms = set(re.findall(r"\w+", query.casefold()))
    if not terms:
        return 0.0
    matches = terms & set(re.findall(r"\w+", text.casefold()))
    return len(matches) / len(terms)


def reciprocal_rank_fusion(
    ranked_lists: list[list[RankedChunk]],
    *,
    limit: int,
) -> list[RankedChunk]:
    """Combine ordered result lists using standard reciprocal-rank fusion."""
    scores: dict[str, float] = {}
    chunks: dict[str, RetrievalChunk] = {}
    for ranked_list in ranked_lists:
        for rank, item in enumerate(ranked_list, start=1):
            key = item.chunk.id
            chunks[key] = item.chunk
            scores[key] = scores.get(key, 0.0) + 1 / (RRF_CONSTANT + rank)
    return [
        RankedChunk(chunks[key], score)
        for key, score in sorted(scores.items(), key=lambda entry: entry[1], reverse=True)[
            :limit
        ]
    ]


async def _rank_sqlite(
    db: AsyncSession,
    *,
    source_type: str,
    user_id: str | None,
    resume_id: str | None,
    internship_ids: list[str] | None,
    query: str,
    query_vector: list[float],
    strategy: str,
    limit: int,
) -> list[RankedChunk]:
    filters = [RetrievalChunk.source_type == source_type]
    if source_type == "resume":
        filters.extend(
            [
                RetrievalChunk.user_id == user_id,
                RetrievalChunk.resume_id == resume_id,
            ]
        )
    else:
        filters.append(RetrievalChunk.user_id.is_(None))
        if internship_ids is not None:
            if not internship_ids:
                return []
            filters.append(RetrievalChunk.internship_id.in_(internship_ids))
    rows = (await db.execute(select(RetrievalChunk).where(*filters))).scalars().all()
    keyword = sorted(
        (
            RankedChunk(row, _keyword_score(query, row.text))
            for row in rows
            if _keyword_score(query, row.text) > 0
        ),
        key=lambda item: item.score,
        reverse=True,
    )[:limit]
    dense = sorted(
        (
            RankedChunk(row, _cosine_similarity(query_vector, row.embedding))
            for row in rows
        ),
        key=lambda item: item.score,
        reverse=True,
    )[:limit]
    if strategy == "keyword":
        return keyword
    if strategy == "dense":
        return dense
    return reciprocal_rank_fusion([keyword, dense], limit=limit)


async def _rank_postgres(
    db: AsyncSession,
    *,
    source_type: str,
    user_id: str | None,
    resume_id: str | None,
    internship_ids: list[str] | None,
    query: str,
    query_vector: list[float],
    strategy: str,
    limit: int,
) -> list[RankedChunk]:
    filters = [RetrievalChunk.source_type == source_type]
    if source_type == "resume":
        filters.extend(
            [
                RetrievalChunk.user_id == user_id,
                RetrievalChunk.resume_id == resume_id,
            ]
        )
    else:
        filters.append(RetrievalChunk.user_id.is_(None))
        if internship_ids is not None:
            if not internship_ids:
                return []
            filters.append(RetrievalChunk.internship_id.in_(internship_ids))
    keyword_results: list[RankedChunk] = []
    dense_results: list[RankedChunk] = []
    if strategy in {"keyword", "hybrid"}:
        ts_query = func.websearch_to_tsquery("english", query)
        keyword_score = func.ts_rank_cd(RetrievalChunk.search_vector, ts_query)
        rows = (
            await db.execute(
                select(RetrievalChunk, keyword_score.label("score"))
                .where(*filters, RetrievalChunk.search_vector.op("@@")(ts_query))
                .order_by(keyword_score.desc())
                .limit(limit)
            )
        ).tuples().all()
        keyword_results = [
            RankedChunk(cast(RetrievalChunk, chunk), float(cast(float, score)))
            for chunk, score in rows
        ]
    if strategy in {"dense", "hybrid"}:
        distance = RetrievalChunk.embedding.cosine_distance(query_vector)
        rows = (
            await db.execute(
                select(RetrievalChunk, distance.label("distance"))
                .where(*filters)
                .order_by(distance.asc())
                .limit(limit)
            )
        ).tuples().all()
        dense_results = [
            RankedChunk(
                cast(RetrievalChunk, chunk),
                max(0.0, 1.0 - float(cast(float, distance))),
            )
            for chunk, distance in rows
        ]
    if strategy == "keyword":
        return keyword_results
    if strategy == "dense":
        return dense_results
    return reciprocal_rank_fusion([keyword_results, dense_results], limit=limit)


async def retrieve_chunks(
    db: AsyncSession,
    *,
    source_type: str,
    user_id: str | None = None,
    resume_id: str | None = None,
    internship_ids: list[str] | None = None,
    query: str,
    strategy: str,
    limit: int,
) -> list[RankedChunk]:
    """Retrieve chunks with user-scoped resume or public posting filters."""
    if source_type not in {"resume", "posting"}:
        raise ValueError(f"Unsupported retrieval source type: {source_type}")
    if source_type == "resume" and (user_id is None or resume_id is None):
        raise ValueError("Resume retrieval requires a user and resume ID")
    query_vector = await asyncio.to_thread(embed_texts, [query])
    if len(query_vector) != 1:
        raise ValueError("Embedding provider returned an unexpected vector count")
    if db.get_bind().dialect.name == "postgresql":
        return await _rank_postgres(
            db,
            source_type=source_type,
            user_id=user_id,
            resume_id=resume_id,
            internship_ids=internship_ids,
            query=query,
            query_vector=query_vector[0],
            strategy=strategy,
            limit=limit,
        )
    return await _rank_sqlite(
        db,
        source_type=source_type,
        user_id=user_id,
        resume_id=resume_id,
        internship_ids=internship_ids,
        query=query,
        query_vector=query_vector[0],
        strategy=strategy,
        limit=limit,
    )


async def retrieve_resume_evidence(
    db: AsyncSession,
    *,
    user_id: str,
    resume_id: str,
    query: str,
    strategy: str,
    limit: int,
) -> list[RankedChunk]:
    """Retrieve supporting resume chunks restricted to one user's reviewed resume."""
    return await retrieve_chunks(
        db,
        source_type="resume",
        user_id=user_id,
        resume_id=resume_id,
        query=query,
        strategy=strategy,
        limit=limit,
    )


async def retrieve_posting_chunks(
    db: AsyncSession,
    *,
    query: str,
    strategy: str,
    limit: int,
    internship_ids: list[str] | None = None,
) -> list[RankedChunk]:
    """Retrieve indexed public posting chunks for evaluation and future search."""
    return await retrieve_chunks(
        db,
        source_type="posting",
        query=query,
        strategy=strategy,
        limit=limit,
        internship_ids=internship_ids,
    )
