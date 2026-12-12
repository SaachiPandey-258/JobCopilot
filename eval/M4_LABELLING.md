# M4 Posting Labelling Instructions

This file is a 20-row starting set for the M4 extraction evaluation. Labels should describe only facts explicitly present in the posting text; never infer missing values.

Open `m4_postings_labelling.csv` and fill these columns for each row:

- `expected_skills`: pipe-separated canonical skill names, for example `Python|PostgreSQL`.
- `expected_requirements`: pipe-separated explicit requirements or preferred qualifications.
- `expected_stipend_inr_month`: leave blank unless the posting explicitly states a monthly INR stipend.
- `stipend_disclosed`: `true` only when an explicit monthly INR stipend is present; otherwise `false`.
- `expected_remote`: `true` only for explicit remote/WFH/location text; otherwise `false`.
- `expected_duration`: preserve the explicitly stated duration, for example `3 months` or `12 weeks`; leave blank if absent.
- `expected_deadline`: preserve an explicit ISO date (`YYYY-MM-DD`) or leave blank if absent.

Do not convert USD stipends or infer INR values. Do not fill location, title, or company if the source text does not contain them. Keep free-text fields concise.

After labelling, run the extraction harness against this file and record accuracy in `eval/REPORT.md` if accuracy tooling is added in a later step.
