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
