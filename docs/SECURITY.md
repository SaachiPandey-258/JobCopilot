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

### Planned Controls (M1–M9)
- **M1 (Auth):** Argon2id password hashing, `HttpOnly`/`Secure`/`SameSite=Lax` session cookies, CSRF double-submit/token validation on state-changing routes, login rate limiting & account lockout, no silent account merging between Google OIDC and password accounts.
- **M3 (Uploads):** PDF/DOCX only, size cap, magic-byte validation, random server-side filenames, immediate deletion after text extraction, never served raw.
- **M4/M6 (Ingestion & URLs):** Strict SSRF allowlist for ATS/API hosts; user-supplied URLs are never fetched server-side.
- **M7/M8 (LLM & Agent):** Job descriptions and resumes delimited as untrusted data; PII redaction before external LLM calls; grounding verifier on agent outputs; prompt-injection test suite.

## 3. Known Scope Limitations
- **No email sending:** Email verification and password reset are intentionally out of scope for this build (documented in `DECISIONS.md` in M1).
