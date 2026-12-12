# JobCopilot Milestone Progress

- [x] **M0: Foundation** — Monorepo scaffold, Docker Compose (`api`, `web`, `postgres+pgvector`), health endpoints, Alembic initial migration, lint/type-check/test tooling, CI workflow, `.env.example`, `README.md`, and `docs/`.
- [x] **M1: Authentication** — Google OIDC + email/password (argon2), server-side sessions, CSRF, Postgres-backed progressive throttling, `/me`, protected web shell.
- [x] **M2: Onboarding and preferences** — Auth hardening (first-party `/api/*` proxy, timing equalization, `email+IP` + IP throttling, `TRUSTED_PROXY_HOPS`, hashed/rotated sessions, PKCE+nonce), 370-skill vocabulary + aliases, role taxonomy, preferences API, onboarding wizard, Settings page, route guard, Playwright e2e tests.
- [x] **M3: Resumes per role, with parsing** — In-memory hardened PDF/DOCX extractor, scanned-PDF detection, rules-first + PII-redacted LLM parser, review-gated `evidence_items`, role-to-resume mapping, synthetic sample resumes, and `/resumes` UI.
- [ ] **M4: Internship ingestion and requirement extraction** — Free public ATS connectors, internship detector, deduplication, rules+LLM requirement extraction, CLI + list UI.
- [ ] **M5: Matching and the internship feed** — Hard filters, soft scoring, explanations, feed UI, save/hide/feedback.
- [ ] **M6: Kanban tracker** — 7-column board, dnd-kit, `application_events`, notes, follow-up dates, manual paste-text add.
- [ ] **M7: RAG (grounded fit explanations) and evaluation** — `fastembed` + pgvector, FTS/dense/hybrid RRF retrieval, grounded fit explanations, `eval/` harness + `REPORT.md`.
- [ ] **M8: The drafting agent** — Hand-written tool-calling loop, budgets, `agent_steps`, grounding verifier, adversarial prompt-injection tests.
- [ ] **M9: Hardening, deployment and pilot** — Free-tier deployment, privacy/terms, account deletion, demo mode, pilot checklist, final README + demo script.
