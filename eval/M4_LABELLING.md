# M4 Posting Labelling Instructions

This live file is a detector-positive set for M4 extraction evaluation. Labels should describe only facts explicitly present in the full posting text; never infer missing values.

Open `m4_postings_labelling.csv` and fill these columns for each row:

- `expected_skills`: pipe-separated canonical skill names, for example `Python|PostgreSQL`.
- `expected_requirements`: pipe-separated explicit requirements or preferred qualifications.
- `expected_stipend_inr_month`: leave blank unless the posting explicitly states a monthly INR stipend.
- `stipend_disclosed`: `true` only when an explicit monthly INR stipend is present; otherwise `false`.
- `expected_remote`: `true` only for explicit remote/WFH/location text; otherwise `false`.
- `expected_duration`: preserve the explicitly stated duration, for example `3 months` or `12 weeks`; leave blank if absent.
- `expected_deadline`: preserve an explicit ISO date (`YYYY-MM-DD`) or leave blank if absent.

Do not convert USD stipends or infer INR values. Do not fill location, title, or company if the source text does not contain them. Keep free-text fields concise.

After labelling, run the M4 accuracy and skill evaluation scripts and record results in
`eval/M4_REPORT.md`.

The current full-text skill mismatch and fixed-split report can be regenerated offline with:

```bash
cd api
.venv/bin/python ../eval/evaluate_m4_skills.py
```

The script uses rows 001–013 as training and 014–026 as held-out, and does not make live
HTTP or LLM calls.

## Live blind sample

The live sample is `eval/m4_postings_labelling_live.csv`. It contains all 26 postings that
the internship detector currently flags, ordered with India/remote postings first. It is
not a random sample of all jobs. Extraction predictions are not included.

For each row:

- Open `full_text_file` for the complete untruncated posting text.
- Use `posting_url` to confirm the source if needed.
- Fill each `expected_*` field with only the source posting's explicit label.
- Use `not stated` whenever the value is absent or ambiguous.
- Do not infer stipend, duration, skills, or deadline values.

Regenerate the live sample after re-running ingestion with:

```bash
cd api
DATABASE_URL='postgresql+asyncpg://jobcopilot:jobcopilot_dev_password@127.0.0.1:5432/jobcopilot' \
DATABASE_URL_SYNC='postgresql+psycopg://jobcopilot:jobcopilot_dev_password@127.0.0.1:5432/jobcopilot' \
.venv/bin/python scripts/live_ingest_and_report.py \
  --board ../data/seed/company_tokens.yaml \
  --live-output ../data/seed/live_internships.json \
  --labelling-output ../eval/m4_postings_labelling_live.csv \
  --report-output ../eval/m4_live_report.json
```
