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
rows 014–026 were held out. Skill names are canonicalized for evaluation so aliases such
as `LLM` / `Large Language Models` are not counted as extraction errors.

| Split | Before pass F1 | After pass F1 | After pass precision / recall |
|---|---:|---:|---:|
| Train 001–013 | 53.1% | 64.6% | 56.2% / 75.9% |
| Held-out 014–026 | 61.9% | 64.1% | 58.6% / 70.7% |

The held-out result is not an independent generalization estimate: rows 004 and 021 have
identical posting bodies but were placed on opposite sides of the requested split. The
labels are also a small, curated, non-random sample. The per-row naming, vocabulary-gap,
genuine-miss, and false-positive breakdown is in
`eval/m4_skill_mismatch_report.md`; regenerate it with:

```bash
cd api
.venv/bin/python ../eval/evaluate_m4_skills.py
```

The LLM comparison runner is `eval/evaluate_m4_llm.py`. It records each row's provider
outcome, caches only validated successes by content hash, and excludes failures and
invalid JSON from LLM accuracy denominators. Only the rules-only offline smoke test was
run during this task; no hosted-model accuracy result is claimed.
