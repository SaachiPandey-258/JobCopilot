# JobCopilot: standing rules

Internships-only job finder and tracker for students in India. Keep this stack: Next.js (App Router, TypeScript, Tailwind) in `web/`, FastAPI in `api/`, Postgres 16 with pgvector.

Read before working: `README.md`, `docs/PROGRESS.md`, `docs/DECISIONS.md`, `docs/UI_AUDIT.md`.

## Branch and CI
- Work on `ui-redesign`. A draft PR to `main` exists so CI runs on every push. Never commit to `main`.
- Small commits. `make check` must pass locally. The owner also runs `make e2e`. CI on the draft PR must be green before every pause.
- Never weaken, delete or skip a test.

## Constraints
- Desktop-first website: 1280px primary, 768px good, 390px only needs to not break.
- Zero cost: free, permissively licensed assets only. No emailing, no auto-applying. Never commit `.env`, secrets or real resumes.
- No resume text in logs. Redact personal data before any hosted LLM call. Backend routes are user-scoped, CSRF-protected on mutations and rate-limited.

## Product and UI
- Make it easy: fewest controls per screen, detail behind a click.
- Neutral look: white and near-black, grey borders. One accent colour only, on the primary button and the active nav indicator. No coloured pills, tinted panels or blue links.
- No developer wording in the UI: no milestone names (M6), "hybrid", "extractive", citation IDs, raw scores, or source badges such as "lever".
- No human-in-the-loop gates: no "Reviewed" status, no review step before using a resume or saving a draft. Keep the automatic grounding verifier. Editing is optional.
- Never invent experience. Suggestions must say "add this only if you genuinely have it".

## Stage workflow
- Work in stages (R1 to R4). Do only the stage requested, then stop.
- At each pause give a short report: commit hashes, CI result, what changed, what could not be verified. Include screenshots at 1280px and 768px.
- Update `docs/PROGRESS.md` and `docs/DECISIONS.md` each stage.

## Stages
- R1 shell, home, internships list: done.
- R2 job detail and "Check my resume".
- R3 resumes: parse and use immediately, skills as chips, structured entries (one card per experience, project, education, certification), one-bullet-one-chunk evidence, migration with backward compatibility, remove role-to-resume mapping in favour of one Default resume, re-run extraction evaluation.
- R4 tracker: remove the "M6" label and duplicated stats, compact cards, side drawer, drag and drop plus a status select, "+ Add" form, all columns inside 1280px.
