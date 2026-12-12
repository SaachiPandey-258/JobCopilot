# JobCopilot (Internships)

A human-in-the-loop **internship** copilot: structured matching, role-specific resumes, kanban application tracking, grounded RAG fit explanations, and an evidence-verified drafting agent.

> **Scope:** Internships only. No auto-applying, no emailing, no scraping of LinkedIn/Internshala/Naukri/Indeed, and no fabricated experience.

## Architecture

- **Web (`web/`):** Next.js (App Router) + TypeScript + Tailwind CSS
- **API (`api/`):** FastAPI (Python 3.12) + SQLAlchemy 2.x + Alembic
- **Database:** PostgreSQL 16 with `pgvector`

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/DECISIONS.md](docs/DECISIONS.md) for details.

## Quick Start (Docker Compose)

1. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```
2. Start PostgreSQL (`pgvector`), API, and Web:
   ```bash
   docker compose up --build
   ```
3. Run database migrations (in another terminal):
   ```bash
   docker compose exec api alembic upgrade head
   ```
4. Verify services:
   - API health: `curl http://localhost:8000/health` → `{"status":"ok"}`
   - API readiness: `curl http://localhost:8000/health/ready` → `{"status":"ok","database":"ok"}`
   - Web app: open `http://localhost:3000`

## Local Development & Checks

### API (`api/`)
```bash
cd api
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/ruff check .
.venv/bin/mypy app tests
.venv/bin/pytest -v
```

### Web (`web/`)
```bash
cd web
npm install
npm run lint
npm run typecheck
npm test
npm run build
```

For the same checks used in CI, run from the repository root:

```bash
make check
```

This runs API Ruff, mypy, and pytest, plus Web ESLint, TypeScript, Vitest, and Next.js build.
Run Playwright separately with `make e2e` (and first run `npx --prefix web playwright install --with-deps chromium` if needed).

## M4 Internship Ingestion

The M4 API supports public, unauthenticated Greenhouse and Lever postings:

```bash
python api/scripts/ingest_internships.py greenhouse <board-token>
python api/scripts/ingest_internships.py lever <site-token>
python api/scripts/ingest_internships.py --all --board data/seed/company_tokens.yaml
cd api && .venv/bin/python scripts/verify_company_tokens.py --candidates ../data/seed/candidate_company_tokens.yaml --delay-seconds 1
cd api && DATABASE_URL='postgresql+asyncpg://jobcopilot:jobcopilot_dev_password@127.0.0.1:5432/jobcopilot' DATABASE_URL_SYNC='postgresql+psycopg://jobcopilot:jobcopilot_dev_password@127.0.0.1:5432/jobcopilot' .venv/bin/python scripts/live_ingest_and_report.py --board ../data/seed/company_tokens.yaml --live-output ../data/seed/live_internships.json --labelling-output ../eval/m4_postings_labelling_live.csv
```

The live labelling file uses real postings and hides extraction predictions. All expected
fields use `not stated` until the owner supplies labels. Label it with
`eval/M4_LABELLING.md`.

The CLI/`POST /internships/ingest` fetches only allowlisted HTTPS hosts. Provider output is
parsed with rules first and optionally sent to the configured LLM only when required fields
remain empty. Stipends are recorded only when explicitly disclosed as INR/month; absent
stipends set `stipend_disclosed=false`.

For extraction accuracy work, label `eval/m4_postings_labelling.csv` using
`eval/M4_LABELLING.md`. Tests use only recorded fixtures in `api/tests/fixtures/` and never
make live HTTP calls.

## M5 Personalized Matching

The internship feed requires completed onboarding. It filters postings by the saved location,
remote-work, and minimum-stipend preferences, then ranks eligible postings using preferred-skill
overlap and local FastEmbed semantic similarity. Missing extracted skills are not a rejection
condition; each result includes its score components and plain-language reasons.

The blend is configurable in `.env` with `MATCHING_SKILL_WEIGHT` and
`MATCHING_EMBEDDING_WEIGHT` (each from 0 to 1, with a positive total), and the model is selected
with `MATCHING_EMBEDDING_MODEL`. FastEmbed downloads model weights on first use and performs
inference locally. Tests inject deterministic vectors; they do not call live HTTP or download a
model. Save, hide, and relevance feedback are stored per user; the feed has saved-only and
include-hidden filters.

## Documentation
- [docs/PROGRESS.md](docs/PROGRESS.md) — Milestone checklist
- [docs/DECISIONS.md](docs/DECISIONS.md) — Architecture Decision Records
- [docs/SECURITY.md](docs/SECURITY.md) — Threat model & security controls
- [docs/PRIVACY.md](docs/PRIVACY.md) — Privacy principles & data handling

## Roadmap (Deferred)
- Gmail-based status tracking
- A/B experiments on resume variants or ranking
- Notifications, email verification, and password reset
