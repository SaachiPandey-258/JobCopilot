# Deployment runbook (free tier)

Nothing here has been deployed yet: it needs accounts and secrets only the owner can create. Every file is ready; the numbered checklist at the end is what the owner does.

## Where each part runs (all free)

| Part | Host | Why |
|---|---|---|
| Website (Next.js) | Vercel Hobby | Free, builds the `web/` folder as is. |
| API (FastAPI) | Render free web service, Docker | Free, 512 MB RAM, sleeps after 15 minutes idle (first request after that takes about a minute). |
| Database | Neon free Postgres | Free, supports the `pgvector` extension. Render's own free database expires after 30 days, so it is not used. |

The browser only talks to the website. The website forwards `/api/*` to the API, so cookies stay first party and CORS is rarely involved.

## What was measured (local, one worker)

- Cold start to a healthy `/health`: 0.6 s. On Render add the image start and wake-up time.
- Memory: 215 MB right after start, about 350 MB after the first ranking (the local embedding model is loaded on first use). That fits in 512 MB, with about 150 MB to spare.
- The embedding model (about 130 MB) is downloaded while the image is built, so a cold start never waits for the internet.
- If memory ever runs out, switch to the no-model fallback with three variables: `MATCHING_EMBEDDING_WEIGHT=0`, `MATCHING_SKILL_WEIGHT=1`, `RETRIEVAL_STRATEGY=keyword`. Ranking then uses skills and preferences only. This path has a test.

## Production settings the API insists on

With `API_ENV=production` the API refuses to start unless: `SECRET_KEY` is random and at least 32 characters, `COOKIE_SECURE=true`, `CORS_ORIGINS` and `FRONTEND_URL` are `https://`, and `TRUSTED_PROXY_HOPS` is at least 1 (2 for Vercel in front of Render). Secrets are only ever set as host environment variables.

Other controls already in place: per-user rate limits (fit checks, notes, resume uploads, account actions), sign-in throttling, CSRF on every write, resume text never logged, personal details removed before any hosted AI call, a health check at `/health` and `/health/ready`, usage counts at `/metrics` (off unless `METRICS_TOKEN` is set; send it as `X-Metrics-Token`), account download and deletion in Settings, and a privacy note at `/privacy`.

## Rollback

- Website: Vercel, Deployments, pick the last good one, Promote to Production.
- API: Render, the service, Events, Rollback to the last good deploy. The start command runs `alembic upgrade head`, which does nothing when the schema is already current.
- Database change gone wrong: from your own computer, `cd api` and run `DATABASE_URL_SYNC=<neon sync url> .venv/bin/alembic downgrade <previous revision>` (revisions are in `api/alembic/versions`; 0012 downgrades safely). Neon also keeps point-in-time history on the free plan for a short window.
- Always roll the API back before the website if both changed.

## Daily care

- `scripts/smoke_test.sh https://<your-site>` after every deploy (creates and deletes one throwaway account; about 10 seconds).
- Weekly: open `/api/metrics` with the token to see which features are used.
- Postings refresh by running `api/scripts/live_ingest_and_report.py` against the production database URL from your computer (free; the API does not fetch job boards by itself).

## Owner checklist (numbered, in order)

1. Create a free account at neon.tech. New project, region closest to India (Singapore). In the SQL editor run `CREATE EXTENSION IF NOT EXISTS vector;`. Copy the connection string.
2. Make two versions of it: for `DATABASE_URL` change the start to `postgresql+asyncpg://`; for `DATABASE_URL_SYNC` use `postgresql+psycopg://`. Keep `?sslmode=require` on the sync one, and use `?ssl=require` on the async one.
3. Create a free account at render.com and connect your GitHub. New, Blueprint, pick this repo, set the blueprint path to `deploy/render.yaml`, branch `main` (merge the pull request first, or pick `ui-redesign` to try it).
4. In Render, fill in the variables marked as secret: `SECRET_KEY` (run `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`), `DATABASE_URL`, `DATABASE_URL_SYNC`, `GEMINI_API_KEY` (already in your `.env`), `METRICS_TOKEN` (any long random string), and leave `CORS_ORIGINS`, `FRONTEND_URL`, `GOOGLE_*` for step 7.
5. Create a free account at vercel.com. Import the repo, set Root Directory to `web`. Add the environment variables `API_INTERNAL_URL` = your Render address (for example `https://jobcopilot-api.onrender.com`) and `NEXT_PUBLIC_API_URL` = `/api`. Deploy. Note the website address.
6. Back in Render, set `CORS_ORIGINS` and `FRONTEND_URL` to the website address (`https://...vercel.app`, no trailing slash) and redeploy.
7. Google sign-in: in console.cloud.google.com, APIs and Services, Credentials, your OAuth client. Under Authorised redirect URIs add `https://<your website>/api/auth/google/callback`; under Authorised JavaScript origins add `https://<your website>`. In Render set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` and `GOOGLE_REDIRECT_URI` (the same callback address).
8. Load the postings: on your computer, from the repo, `cd api && DATABASE_URL=<async url> DATABASE_URL_SYNC=<sync url> .venv/bin/python scripts/live_ingest_and_report.py --labelling-output /tmp/lab.csv --report-output /tmp/rep.json`.
9. Run `scripts/smoke_test.sh https://<your website>`. All lines should say ok.
10. Sign up with your own account, upload your resume, open an internship and press "Check my resume". Then try Settings, Download my data.
11. Only when everything is green, tag the release: `git tag m9-ready && git push origin m9-ready` (CI on the pull request must be green first).
