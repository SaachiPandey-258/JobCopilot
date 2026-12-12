# Architecture & Engineering Decisions

This log records key technical decisions, alternatives considered, and rationale.

---

## ADR-001: Modular Monolith over Microservices
- **Milestone:** M0
- **Decision:** Build JobCopilot as a single FastAPI modular monolith (`api/app/*`) paired with a Next.js App Router frontend (`web/`) and a single PostgreSQL 16 + `pgvector` database.
- **Alternatives:** Separate microservices for ingestion, matching, RAG, and agent; Celery + Redis task queue.
- **Why:** Keeps deployment within zero-cost free tiers (single API container + static/SSR web + managed Postgres), eliminates distributed-system overhead, and allows clean module boundaries (`auth`, `resumes`, `internships`, `matching`, `tracker`, `retrieval`, `agent`, `llm`) without network hops.

## ADR-002: PostgreSQL 16 with pgvector for Relational, Full-Text, and Vector Storage
- **Milestone:** M0
- **Decision:** Use PostgreSQL 16 with `pgvector` for relational data, Postgres full-text search (`tsvector`), and dense embeddings (`vector`).
- **Alternatives:** Dedicated vector DB (Qdrant, Pinecone, Chroma) alongside Postgres.
- **Why:** Free-tier managed Postgres providers (Neon, Supabase) include `pgvector` out of the box. One database means transactional consistency between `evidence_items` and their embeddings, hybrid RRF queries in SQL, and fewer services to host or back up.

## ADR-003: Synchronous Psycopg v3 for Alembic + Asyncpg for FastAPI Runtime
- **Milestone:** M0
- **Decision:** Use `asyncpg` (`postgresql+asyncpg://`) for FastAPI request handling and `psycopg` v3 (`postgresql+psycopg://`) for Alembic migrations and CLI jobs.
- **Alternatives:** Pure sync SQLAlchemy everywhere; async Alembic `env.py`.
- **Why:** FastAPI benefits from async I/O under concurrent requests, while standard sync Alembic migrations are simpler, battle-tested, and avoid nested event-loop issues in CLI scripts.

## ADR-004: Zero-Cost Tooling and CI Stack
- **Milestone:** M0
- **Decision:** Use `ruff` (lint + format), `mypy` (strict static typing), `pytest` (API tests), ESLint + Prettier + TypeScript (web), `vitest` (web unit tests), and GitHub Actions for CI.
- **Alternatives:** Black/Flake8/isort separately; Jest; paid CI/monitoring.
- **Why:** `ruff` replaces multiple Python tools at high speed; `vitest` is fast and native to modern ESM/TypeScript; GitHub Actions provides generous free minutes for public repos.
