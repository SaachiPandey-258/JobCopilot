# M4 Extraction Accuracy

Evaluated on 26 owner-labelled, detector-positive live postings.

## Per-field results

| Field | Exact/combined matches | Accuracy |
|---|---:|---:|
| Stipend amount + disclosure | 26/26 | 100.0% |
| Stipend disclosure | 26/26 | 100.0% |
| Duration | 26/26 | 100.0% |
| Deadline | 26/26 | 100.0% |

## Skills

| Metric | Result |
|---|---:|
| Exact row match | 3/26 (11.5%) |
| Micro precision | 42.9% |
| Micro recall | 47.4% |
| Micro F1 | 45.0% |
| True positives | 54 |
| False positives | 72 |
| False negatives | 60 |

The labelled set is stored at `eval/m4_postings_labelled_live.csv`. Reproduce the
calculation with:

```bash
cd api
.venv/bin/python ../eval/evaluate_m4_accuracy.py
```

Machine-readable output is written to `eval/m4_accuracy.json`.

## M4 skills train/held-out follow-up

A per-row mismatch audit now uses the complete recorded text files referenced by
`m4_postings_labelled_live.csv`. Rows 001–013 were used for one vocabulary/alias pass;
rows 014–026 were held out. Exact duplicate posting bodies are grouped before scoring:
rows 004 and 021 are identical, so row 021 is excluded and row 004 remains in training.

| Split | Before-pass F1 | Previous post-pass F1 | Corrected post-pass F1 | Corrected precision / recall |
|---|---:|---:|---:|---:|
| Train 001–013 | 53.1% | 64.6% | 64.6% | 56.2% / 75.9% |
| Held-out 014–026 | 61.9%* | 64.1%* | 61.4% | 56.45% / 67.31% |

*Both earlier held-out scores included both copies of the duplicate body. Excluding row
021 reduced the latest held-out F1 by **2.7 percentage points**. The pre-pass held-out
score's per-row predictions were not retained, so it cannot be recomputed on the
corrected split. The corrected held-out set is still small and curated, not a broad
generalization estimate. The per-row naming, vocabulary-gap, genuine-miss, and
false-positive breakdown is in
`eval/m4_skill_mismatch_report.md`; regenerate it with:

```bash
cd api
.venv/bin/python ../eval/evaluate_m4_skills.py
```

The Groq comparison used `openai/gpt-oss-20b`. The first run made provider attempts on
13 training rows: 6 returned valid structured results and 7 failed after retries; all
13 held-out rows were skipped after the per-user cap was reached. Failed and skipped
rows are excluded from LLM scores. Exact duplicate handling leaves 12 unique held-out
rows, with **zero successful LLM rows**, so there is no held-out LLM accuracy estimate.

The six successful training results were re-scored from the content-hash cache without
making additional provider calls. On those same six rows, rules-only skill F1 was
70.4% and LLM skill F1 was 41.1%; both were 6/6 exact for stipend, duration, and
deadline. This small, success-selected training subset is not evidence that the LLM is
generally worse or better. The full corrected per-row statuses and split metrics are
in `eval/m4_llm_report.json`. Reproduce the no-network cache-only report with:

```bash
cd api
GROQ_MODEL=openai/gpt-oss-20b LLM_PROVIDER=groq LLM_MODEL= GEMINI_API_KEY= \
  .venv/bin/python ../eval/evaluate_m4_llm.py --cache-only
```

The provider run hit rate limits and the configured per-user cap; no more provider
calls were made in this session. The API quota tracker is currently in-memory, so a
process restart resets its local counter; do not use a restart to bypass a daily cap.
