# Architecture Overview (`ARCHITECTURE.md`)

JobCopilot is a **modular monolith** web application built for zero-cost hosting on free tiers.

## Components
- **`web/` (Next.js App Router + TypeScript + Tailwind):** User interface for auth, onboarding, resume management, internship feed, kanban tracker, grounded fit explanations, and drafting agent review.
- **`api/` (FastAPI + SQLAlchemy 2.x + Alembic):** Modular backend organized by domain:
  - `core`: settings, structured logging, middleware, security helpers
  - `db`: SQLAlchemy base, session management, pgvector support
  - `auth`, `onboarding`, `resumes`, `internships`, `matching`, `tracker`, `retrieval`, `agent`, `llm` (implemented progressively across M1–M8)
- **`postgres` (PostgreSQL 16 + `pgvector`):** Single data store for relational tables, full-text search (`tsvector`), and vector embeddings.

## Local Development Topology
```
[Browser :3000] ---> [Next.js Web :3000] ---> [FastAPI API :8000] ---> [Postgres+pgvector :5432]
```
