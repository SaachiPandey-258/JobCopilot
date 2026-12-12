# Security & Threat Model (`SECURITY.md`)

This document tracks JobCopilot's security posture, threat model, and controls across milestones.

## 1. Assets to Protect
- User credentials (argon2 password hashes, Google OIDC `sub`, server-side session tokens).
- User resumes & parsed `evidence_items` (personal data; original files discarded after parsing).
- Application tracking history and notes.
- API keys / OAuth secrets (stored in `.env`, never committed).

## 2. Threat Model & Controls (Updated per Milestone)

### M0: Foundation
- **Secrets management:** `.env` is git-ignored; `.env.example` contains only non-secret placeholders.
- **CORS:** Locked to `CORS_ORIGINS` env var (default `http://localhost:3000`), never `*` with credentials.
- **Structured logging:** JSON logs with `request_id`; never log request bodies, cookies, or secrets.
- **Container hygiene:** Non-root user in Dockerfiles where applicable; minimal base images.

### Implemented Controls
- **M1 (Auth) & Hardening:**
  - Argon2id password hashing (`argon2-cffi`, 10–128 chars) with equalized login error messages and dummy Argon2id verification on unknown emails.
  - Server-side sessions in Postgres (`sessions` table): random 32-byte tokens, SHA-256 hashed at rest, rotated on every login/signup/OIDC callback, and carried in HMAC-signed `HttpOnly`, `SameSite=Lax`, env-configurable `Secure` cookies (`jc_session`) proxied through Next.js `/api/*` rewrites so cookies stay first-party.
  - CSRF protection (`X-CSRF-Token` constant-time verified against `session.csrf_token` on state-changing routes).
  - Postgres-backed progressive throttling (`auth_throttles`) keyed on `email+IP` (`account_ip`) plus a separate per-IP (`ip`) limit, with configurable `TRUSTED_PROXY_HOPS` for `X-Forwarded-For` parsing.
  - Google OIDC via Authlib with signed short-lived state/nonce/PKCE (`S256`) cookie (`jc_oidc_state`), `email_verified` enforcement, and no silent merging with existing password accounts.
- **M3 (Resumes & Parsing):**
  - In-memory PDF/DOCX processing only (original binary never persisted to disk).
  - Strict upload hardening: `.pdf`/`.docx` extension + magic-byte signature (`%PDF-`, `PK\x03\x04` + `word/document.xml`), 5 MB size cap, 10-page PDF cap, 20 MB DOCX decompressed ZIP-bomb cap, 10s parse timeout, and scanned-PDF rejection.
  - Resume text never logged; PII (`[EMAIL]`, `[PHONE]`, `[LINK]`, `[ADDRESS]`, `[NAME]`) redacted before any external LLM call; resume text delimited in `<UNTRUSTED_RESUME_TEXT>` tags.
  - `evidence_items` are only persisted after explicit user review.

### Planned Controls (M4–M9)
- **M4/M6 (Ingestion & URLs):** Strict HTTPS-only exact-host SSRF allowlist for Greenhouse and Lever ATS APIs; redirects are disabled and user-supplied URLs are never fetched server-side.
- **M4 (Job Descriptions):** Job text is delimited as `<UNTRUSTED_JOB_DESCRIPTION>` in every external LLM prompt, and the LLM is called only when rules leave required fields empty.
- **M4 (Stipends):** Only explicit INR/month values are disclosed. USD, GBP, EUR, and other currencies are not converted and are currently treated as undisclosed.
- **M8 (LLM & Agent):** Job descriptions and resumes delimited as untrusted data; PII redaction before external LLM calls; grounding verifier on agent outputs; prompt-injection test suite.

### M7 Retrieval Controls
- Resume evidence is indexed only from reviewed evidence items, with authenticated user and resume IDs applied to every resume retrieval query.
- Embeddings are generated locally; M7 evidence retrieval does not send resume content to a hosted LLM or embedding provider.
- Evidence responses include source chunk IDs and section labels, and Web renders returned text as React text rather than HTML.
- The evidence endpoint is a CSRF-protected mutation-style `POST`; feed labels and resume evidence-label CSVs are written only under ignored `eval/private/`. Tests use local data and mocked embeddings, not live HTTP or model downloads.

### M8 Drafting Controls
- The drafting route and tracker attachment require authenticated, user-scoped records and CSRF on every mutation. Draft cache IDs, tracker-card IDs, resumes, and cited chunks are rechecked against the signed-in user before attachment.
- Only reviewed resume evidence is retrieved; names, email addresses, phone numbers, links, addresses, and postal codes are redacted before a hosted LLM call. Resume text is never logged.
- Posting descriptions, redacted resume evidence, and prior model claim proposals are explicitly delimited as untrusted data in every prompt. JSON angle brackets are escaped, and tool history contains summaries rather than raw tool results.
- Every displayed or attached claim must be an exact normalized excerpt from a retrieved cited chunk; edited claims are checked again at attachment. Unsupported claims are rejected, not silently preserved.
- Persistent UTC daily per-user and global call reservations enforce limits before each model call. Drafts have configured step, token, output, and timeout bounds; unavailable/capped providers use the deterministic extractive fallback.
- Cache entries are keyed by user and content hash. Tests use recorded responses, local embeddings, and SQLite; they make no live provider or HTTP calls. The current evaluation fixtures are synthetic and are only a verifier/fallback sanity check, not evidence of real-world drafting quality.

## 3. Known Scope Limitations
- **No email sending:** Email verification and password reset are intentionally out of scope for this build (documented in `DECISIONS.md` in M1).
- **Signup email enumeration:** Because email verification is out of scope, `POST /auth/signup` returns `409 Conflict` when an email is already registered, which allows account-existence enumeration on signup. Login (`POST /auth/login`) returns identical `401 Invalid email or password` responses with equalized Argon2id timing.

### M9 Deployment Controls
- With `API_ENV=production` the API refuses to start with the development secret, insecure cookies, non-https origins or no trusted proxy hop count (`validate_production` in `app/core/config.py`, tested).
- Per-user rate limits cover fit checks, notes, resume uploads and account actions; sign-in keeps its Postgres-backed throttle.
- Account export leaves out password hashes, CSRF tokens and Google subject ids. Account deletion removes every row that carries the user id, then the user and the session.
- `/metrics` returns route-level usage counts only (no user data) and answers 404 unless `METRICS_TOKEN` is set and sent in `X-Metrics-Token`.
- Resumes no longer wait for a review step; the grounding verifier is the safety check for model output. Older sections above that say "reviewed" describe earlier milestones.
- Secrets live only in host environment variables; the repo holds names, never values.
