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

## One-Click Start (macOS)

Install Homebrew once if it is not already available, then double-click `start.command`.
The launcher installs missing uv/Python/Node/PostgreSQL dependencies, creates
`.env` from `.env.example` only when needed, installs API and Web packages, starts
PostgreSQL 16 with pgvector, applies database migrations, and opens the app at
`http://localhost:3000`. It never overwrites an existing `.env`.

The API and Web run in the Terminal window opened by Finder. Press Ctrl+C in that window
to stop them; PostgreSQL remains running as a Homebrew service and the database volume
is preserved. To stop PostgreSQL too, run `brew services stop postgresql@16`.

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

## M7 Retrieval and Evaluation

The internship feed can retrieve extractive resume evidence for each extracted posting
requirement using keyword, dense, or hybrid ranking. Resume indexing uses only reviewed
evidence items and local embeddings; results cite the source chunk and section. No resume text
is sent to a hosted LLM for this feature.

To export your feed thumbs-up/down labels, generate a private evidence-labeling CSV, and
evaluate recorded rankings (run from the repository root):

```bash
cd api
.venv/bin/python scripts/export_m7_feed_labels.py --user-id <your-user-id>
.venv/bin/python scripts/create_m7_evidence_labels.py --user-id <your-user-id>
```

In `eval/private/m7_evidence_labels.csv`, label each candidate's `relevance` from `0` (not
supporting) to `3` (strong support). Keep that file private; it contains resume text. Then
generate strategy rankings and the report:

```bash
cd api
.venv/bin/python scripts/run_m7_retrieval.py --labels ../eval/private/m7_evidence_labels.csv
cd ..
api/.venv/bin/python eval/evaluate_retrieval.py
```

The report separates train and held-out metrics and warns when either split has fewer than 10
queries or 10 relevant judgments. Feed feedback is grouped into a small number of preference
queries, so it may be useful for labels but is not by itself enough to establish retrieval
quality.

## M8 Review-Only Drafting

From the internship feed, choose a reviewed resume and generate a grounded fit note with
suggested resume-bullet emphasis. Review and edit every claim before attaching it to a
tracker card. Claims must remain exact excerpts from the cited resume chunks; unsupported
edits are rejected. The workflow never emails, submits, or auto-applies. Hosted LLM use is
optional and disabled in rules-only mode; resume identifiers are redacted before any hosted
call, and prompts treat job descriptions and resume evidence as untrusted data.

Run the recorded, synthetic verifier check with:

```bash
api/.venv/bin/python eval/evaluate_m8.py
```

The generated [M8 report](eval/M8_REPORT.md) excludes failed calls and explicitly describes
the fixture set's limitations; it is not a real-user drafting-accuracy estimate.

## Documentation
- [docs/PROGRESS.md](docs/PROGRESS.md) — Milestone checklist
- [docs/DECISIONS.md](docs/DECISIONS.md) — Architecture Decision Records
- [docs/SECURITY.md](docs/SECURITY.md) — Threat model & security controls
- [docs/PRIVACY.md](docs/PRIVACY.md) — Privacy principles & data handling

## Roadmap (Deferred)
- Gmail-based status tracking
- A/B experiments on resume variants or ranking
- Notifications, email verification, and password reset
