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

## ADR-005: Progressive Throttling in Postgres Instead of Hard Lockout
- **Milestone:** M1
- **Decision:** Store login failure counters and `blocked_until` timestamps in Postgres (`auth_throttles`) keyed by both `(scope="account", key=email)` and `(scope="ip", key=client_ip)` using exponential backoff (3 free attempts, then 5s, 15s, 60s, 300s, 900s cooldowns within a 15-minute rolling window).
- **Alternatives:** Permanent/hard account lockout; Redis-backed rate limiting; in-memory counters.
- **Why:** Hard lockouts allow attackers to DoS legitimate users by deliberately failing logins; progressive throttling slows brute-force attacks while letting legitimate users recover without admin intervention. Storing state in Postgres avoids adding Redis (ADR-001) and survives API restarts/cold starts.

## ADR-006: Env-Configurable Cookie Secure Flag & Double-Submit CSRF
- **Milestone:** M1
- **Decision:** Set `jc_session` (`HttpOnly`, `SameSite=Lax`, signed via `itsdangerous`) and `jc_csrf` (readable by JS, `SameSite=Lax`) with `Secure` controlled by `COOKIE_SECURE` (`false` for local HTTP dev, `true` in production HTTPS). State-changing authenticated routes require `X-CSRF-Token` matching `session.csrf_token`.
- **Alternatives:** Hardcoded `Secure=True` (breaks `http://localhost` in Safari/some browsers); Bearer tokens in `localStorage`.
- **Why:** `HttpOnly` cookies prevent XSS token theft; `COOKIE_SECURE` keeps local development frictionless while enforcing `Secure` in production.

## ADR-007: No Silent Account Merging & No Email Verification/Password Reset
- **Milestone:** M1
- **Decision:** (1) If Google OIDC returns an email that already belongs to an email-and-password account (`google_sub is None`), reject the login and redirect with `account_exists_password` rather than silently linking. (2) Omit email verification and password reset in this build.
- **Alternatives:** Auto-merging on verified Google email; integrating an SMTP/email provider.
- **Why:** (1) Prevents pre-hijacking or unexpected credential-provider confusion; explicit linking after password sign-in is safer. (2) Sending any email is a hard non-goal in this build.

## ADR-010: Public ATS Connectors, Strict Host Allowlists, and Rules-First M4 Extraction
- **Milestone:** M4
- **Decision:** Support only publicly documented, unauthenticated Greenhouse Job Board and Lever Postings APIs. Greenhouse requests use `GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true`; Lever requests use `GET https://api.lever.co/v0/postings/{site}?mode=json&limit=...` (EU uses `https://api.eu.lever.co/v0/postings/{site}?mode=json&limit=...`). Fetching is HTTPS-only, redirects are disabled, and the destination hostname must exactly match an allowlist. M4 uses rules-first extraction and calls the configured LLM only when required fields remain empty.
- **Official sources:** [Greenhouse Job Board API](https://docs.greenhouse.io/job-board.html) (list and retrieve formats, `content=true`, public unauthenticated reads); [Lever Postings API repository](https://github.com/lever/postings-api) (API format, global/EU hosts, `mode=json`, pagination with `skip`/`limit`, published postings only).
- **Alternatives:** Scraping ATS-hosted HTML or broad third-party aggregators.
- **Why:** Official JSON endpoints are stable, keyless, and free. An exact-host allowlist prevents URL/redirect SSRF. HTML scraping would be brittle and is non-goal scope.
- **Stipend/compensation:** Stipends are extracted only when an explicit monetary monthly stipend or range is present. Absence always yields `stipend_disclosed=false`; the system never guesses or converts an undisclosed value.
- **Currency scope:** Non-INR stipends (including USD, GBP, EUR, and other currencies) are currently treated as undisclosed. The parser does not convert or infer an INR amount. Ashby was deliberately dropped as an M4 provider because its current public official endpoint format was not verifiable from the available official documentation; Greenhouse and Lever endpoint formats were verified and recorded above.
- **Groww/Greenhouse EU host:** Groww's standard Greenhouse API at `boards-api.greenhouse.io/v1/boards/groww/jobs?content=true` works and returns EU-board job URLs. The separate `job-boards.eu.greenhouse.io/groww/jobs` HTML host returns 404, so no EU-only API host is needed. The EU host is not used for live ingestion.

## ADR-008: First-Party Proxy Rewrites, Hashed/Rotated Sessions, and Email+IP Throttling
- **Milestone:** M2 (Auth Hardening)
- **Decision:** Proxy browser API calls through Next.js `/api/*` rewrites (`API_INTERNAL_URL`), hash session tokens with SHA-256 at rest and rotate on login, equalize login timing with a dummy Argon2id check, key account throttling on `email+IP` alongside a separate per-IP limit with `TRUSTED_PROXY_HOPS`, and enforce PKCE (`S256`) + `nonce` on Google OIDC.
- **Alternatives:** Direct cross-origin CORS cookies; global per-email throttling; trusting raw `X-Forwarded-For`.
- **Why:** First-party `/api/*` rewrites avoid third-party cookie restrictions; `email+IP` throttling prevents an attacker from locking out a victim's email from another IP; hashed/rotated sessions limit DB-leak and session-fixation blast radius.

## ADR-009: In-Memory Hardened Resume Parsing, Rules-First Mode, and Review-Gated Evidence
- **Milestone:** M3
- **Decision:** Process uploaded PDF/DOCX bytes entirely in memory (`io.BytesIO`), enforce size/page/decompressed-ZIP/timeout caps, detect scanned PDFs, run a deterministic rules parser first with optional PII-redacted `LLMClient` refinement (`LLM_PROVIDER=rules_only` by default), and require explicit user review (`PUT /resumes/{id}/review`) before creating `evidence_items`.
- **Alternatives:** Disk-backed upload storage; sending raw unredacted resumes to hosted LLMs; auto-creating evidence items on upload.
- **Why:** In-memory processing avoids disk cleanup/path-traversal risks; rules-first mode works at zero cost without external API keys; PII redaction protects user privacy on free-tier LLMs; review-gating prevents parser mistakes or prompt-injected text from polluting grounded evidence.
- **Milestone:** M2 (Auth Hardening)
- **Decision:** Proxy browser API calls through Next.js `/api/*` rewrites (`API_INTERNAL_URL`), hash session tokens with SHA-256 at rest and rotate on login, equalize login timing with a dummy Argon2id check, key account throttling on `email+IP` alongside a separate per-IP limit with `TRUSTED_PROXY_HOPS`, and enforce PKCE (`S256`) + `nonce` on Google OIDC.
- **Alternatives:** Direct cross-origin CORS cookies; global per-email throttling; trusting raw `X-Forwarded-For`.
- **Why:** First-party `/api/*` rewrites avoid third-party cookie restrictions; `email+IP` throttling prevents an attacker from locking out a victim's email from another IP; hashed/rotated sessions limit DB-leak and session-fixation blast radius.

## ADR-011: Local Hybrid Internship Matching
- **Milestone:** M5
- **Decision:** Apply location, remote-work, and disclosed-stipend preferences as hard eligibility filters, then rank eligible postings using configurable preferred-skill overlap and local FastEmbed semantic similarity. Missing extracted skills never reject a posting. Return match components and reasons, and persist save/hide/relevance actions by `(user_id, internship_id)`.
- **Alternatives:** Skill-only ranking; hosted embedding APIs; treating absent extracted skills as a failed match.
- **Why:** Rules remain interpretable and enforce non-negotiable preferences; local embeddings avoid per-request provider charges and prevent posting/profile text from being sent to an embedding service. Configurable weights let skill extraction weakness affect ranking without becoming a hard failure.
- **Configuration and privacy:** `MATCHING_SKILL_WEIGHT`, `MATCHING_EMBEDDING_WEIGHT`, and `MATCHING_EMBEDDING_MODEL` control the blend. The FastEmbed model weights are downloaded on first use; inference runs locally. Unit tests use recorded postings and injected deterministic vectors, with no live HTTP/model downloads.

## ADR-012: User-Scoped Application Tracker and Status History
- **Milestone:** M6
- **Decision:** Store each application as a user-owned tracker card with one of seven configured columns (Saved, Applied, Online Assessment, Interview, Offer, Rejected, Withdrawn), explicit allowed transitions, and a persisted position within its column. Record initial status and every status change in a separate history table. Saving or marking a feed posting as applied creates or updates the signed-in user's card; users can also create manual cards.
- **Alternatives:** Treat saved feed actions as the tracker; allow arbitrary status changes; keep ordering/history only in the browser.
- **Why:** A dedicated card gives users a durable workflow across sessions, while explicit transitions and per-user history support later analytics without exposing other users' applications. API reads and writes scope by user ID, and all mutations require CSRF validation.
- **UX and safety:** The board supports drag-and-drop plus keyboard-accessible move and ordering controls. Updates are optimistic and roll back on failure. Notes render as text; resume references must belong to the same user. The tracker does not email, auto-apply, or integrate with Gmail.

## ADR-013: M4 Extraction Evaluation and Configurable LLM Fallbacks
- **Milestone:** M4 follow-up before M7
- **Decision:** Keep `rules_only` as the default. When an LLM provider is explicitly enabled, read the primary model from `LLM_MODEL` (provider-specific defaults remain configurable), retry HTTP 429/503 with bounded exponential backoff and jitter, and pace consecutive requests. Gemini tries its configured fallback model and then Groq when `GROQ_API_KEY` is present. Cache only schema-validated successes; scope the API's in-memory cache key by user to avoid sharing resume-derived results between accounts. The M4 evaluator persists successful posting-only results by content hash and excludes failed/invalid results from accuracy denominators.
- **Alternatives:** Treat transient failures as scores; retry indefinitely; cache failed responses; query provider model catalogs at application startup.
- **Why:** Provider outages must not bias extraction accuracy, retries must respect rate limits, and local rules-only mode must continue to work without network access or hosted-model charges. No provider catalog request is made at startup, keeping startup offline-capable.
- **Evaluation:** The M4 skill audit uses the exact requested row split and full recorded text. Rows 004 and 021 contain identical posting bodies across the split, so the held-out score is explicitly caveated as contaminated.

## ADR-014: Local, User-Scoped Retrieval with Extractive Evidence
- **Milestone:** M7
- **Decision:** Chunk internship postings and reviewed resume evidence with section labels; generate embeddings locally; support Postgres keyword FTS, pgvector cosine ranking, and hybrid reciprocal-rank fusion. Return the best reviewed resume evidence per extracted posting requirement with scores and source chunk IDs. Keep the strategy configurable and allow a request-level choice.
- **Alternatives:** Hosted embeddings, a separate vector database, LLM-generated resume claims, or using unreviewed resume text.
- **Why:** Local embeddings avoid per-request service costs and external resume disclosure. Review-gated evidence and source citations make fit output inspectable and reduce unsupported claims. Postgres keeps keyword/vector retrieval in the existing zero-cost database stack.
- **Access and evaluation:** Resume chunks are indexed and queried with both authenticated user ID and resume ID; mutations use CSRF. Evaluation uses recorded posting labels or private user feed feedback, never live HTTP. Resume-containing evidence-label CSVs and generated runs stay under ignored `eval/private/`. Metrics include Hit@1/3/5, MRR, and nDCG@5 per source, strategy, and split; reports explicitly warn when each split has fewer than 10 queries or relevant judgments. No hosted LLM is used for evidence retrieval.

## ADR-015: Review-Only, Citation-Grounded Drafting
- **Milestone:** M8
- **Decision:** Generate a short fit note and resume-bullet emphasis from a chosen internship and reviewed resume using a bounded hand-written tool loop (`get_posting`, `list_requirements`, `retrieve_evidence`, `check_claim`, `draft`). Use an extractive fallback when the provider is unavailable or capped. Require explicit user review before attaching the draft to a same-internship tracker card.
- **Alternatives:** Auto-send applications or emails; use a general-purpose agent framework; accept free-form unsupported claims; send unredacted resume text to hosted providers.
- **Why:** The workflow assists with drafting while keeping the user in control and grounding every saved claim in inspected resume evidence. Exact normalized excerpts and source chunk IDs make grounding testable, including after user edits.
- **Limits and privacy:** Posting text, redacted resume evidence, and prior model proposals are delimited as untrusted in each prompt. Personal identifiers are redacted before hosted calls and resume content is never logged. Step, estimated-token, output-token, timeout, and persistent UTC user/global daily-call limits are enforced. The content-hash cache is user-scoped; failed/cap-limited runs are not cacheable.
- **Evaluation:** `eval/evaluate_m8.py` scores 10 successful synthetic recorded postings and excludes one failed fixture. It reports a 10% unsupported-claim rate and 100% evidence requirement coverage. This small synthetic check validates the verifier path only; it is not a real-user quality estimate. Tests make no live HTTP or LLM calls.

## ADR-016 · Desktop website design

- U1, 13 December 2026. This is a desktop-first website, not a mobile app.
- Prioritize typography, spacing and navigation at 1280px and larger. Adapt the layout at 768px with a keyboard-accessible collapsed menu. At 390px ensure usable controls and no document overflow. No bottom tab bar.
- Keep the desktop Kanban board. Horizontal scrolling is acceptable on narrow screens.
- Use an original text wordmark, system fonts, white and neutral surfaces, and one blue accent. No external brand assets, fonts, icons or imagery are included.
- Use shared loading, error with Retry, and empty states. Keep API contracts unchanged.

## ADR-017 · R1 browsing and preference ranking

13 December 2026. R1–R4 supersede the former U2–U4 redesign stages. Implement and pause after each stage. R1 covers the shell, signed-in home and internship browsing. The deterministic resume rubric and note workflow belong to R2, resume schema and review-gate removal to R3, and tracker changes to R4.

Use white and near-black, grey borders and grey badges. Reserve the accent for the primary action and active navigation indicator. The shared sticky navbar uses an 80px desktop header and 72px tablet header on every route, with one content grid. Desktop remains primary.

Preferences rank internships rather than excluding them. Existing skill and semantic similarity form the base score. Multiply it by 0.8 + 0.1 for a location preference match + 0.1 for a stipend preference match. Location matching preserves relocation and remote choices. Unknown stipends match only when the user permits undisclosed stipends. These choices affect rank and the optional preferred-only view. The score remains an ordering signal, not a probability of success.

Keep Hide as an explicit exclusion and preserve per-user actions. Show the hidden count with a reversible Show hidden control. Browser filters are explicit and use the entire authorized list of internships, including hidden rows returned with the existing include_hidden option. The optional matches_preferences response field is additive. Existing response fields and action contracts remain intact. The standalone strict matching mode remains tested for comparison with the previous behavior.

Search includes title, company and description. Role and location are exact user-selected values from the available posting set. An explicit stipend minimum requires a known amount. Empty-state diagnosis reports the largest independent exclusion count from the visible base set, with a single reset. Ties use the filter order. No hosted model or external ingestion is required for browsing.

## ADR-018 · Deterministic resume check and unreviewed resumes

13 December 2026. R2 adds "Check my resume" and a short note.

- **Score.** A deterministic, config-weighted rubric (see [FIT_RUBRIC.md](FIT_RUBRIC.md)) gives 0 to 5 in half points. No model scores anything, so results are testable, cacheable and explainable. It is labelled an estimate, not an ATS score. The existing 0 to 100 "match" on cards is a ranking signal for ordering the feed and is not the same thing; the card shows it as a percentage and the check shows the 5-point fit. Reconciling the two is left for a later stage.
- **Resumes.** The check reads the parsed content of any resume the user has uploaded. It does not require the old "reviewed" status, because the product no longer has a review gate. R3 will remove the gate and the role-to-resume mapping in the resume screen. Until then the check still honours the existing default mapping as a tie-break.
- **Evidence.** Supporting lines are built from parsed experience, projects, education and summary lines, never from the skills list, and are not taken from the retrieval index. This keeps R2 independent of R3's schema change. The earlier retrieval and draft routes remain for their own tests.
- **Note.** The note reuses the bounded tool loop, the exact-excerpt verifier and the deterministic fallback from the drafting agent. A model can only choose among retrieved resume lines. The note text around the lines is fixed, so it cannot add claims. Resume lines are redacted before any hosted call and results are cached per user by content hash. A failed or capped model run is not cached.
- **Feedback.** "Not right?" stores a per-user, per-posting flag keyed by a hash of the requirement. It removes the row from that user's score and can be undone. It does not change the posting for anyone else.
- **Limits.** Rate limiting is per process, in memory, like the other per-process counters. Model calls are also capped per day in the database.
- **Alternatives considered.** An LLM-judged score (not repeatable, costs calls); embedding similarity for coverage (hides why a row is missing); reusing the retrieval index (couples R2 to R3).

## ADR-019 · Resumes are used immediately; cards and one default

Decision: no review step. Upload parses the file, stores one card per entry and one evidence item per bullet, and makes the first resume the default. The cards are the source of truth and the old flat lists are derived from them so older code keeps working. Role-to-resume mapping is dropped; "Check my resume" picks the best resume itself.
Why: the review gate added a click without adding safety (the grounding verifier already checks every claim), and per-role mapping was a setting almost nobody needs.
Trade-off: a parse mistake is used until the user fixes it; editing stays one click away on the card.

## ADR-020 · Tracker is a board plus a drawer

Decision: cards show only what is needed to recognise them; everything editable moves to a side drawer. Duplicate stats were removed because the column headings already carry the counts.
