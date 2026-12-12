# "Check my resume" rubric

Version `fit-rubric-v1`. The score is a deterministic estimate of how well one resume covers one posting. It is **not an ATS score** and not a prediction of the outcome. The same posting, resume and saved preferences always give the same result. No model is involved in scoring.

Weights live in configuration, not in code: `FIT_WEIGHT_REQUIRED`, `FIT_WEIGHT_PREFERRED`, `FIT_WEIGHT_ELIGIBILITY`, `FIT_WEIGHT_EVIDENCE` (see `.env.example`, defaults below). They are relative. A component that does not apply to a posting is dropped and the remaining weights are renormalised.

| Component | Default weight | What it measures (0 to 1) |
|---|---|---|
| Required skills | 0.50 | Share of required requirements the resume covers |
| Nice-to-have skills | 0.15 | Share of nice-to-have requirements covered |
| Eligibility | 0.15 | Share of eligibility checks passed (location, graduation year) |
| Evidence strength | 0.20 | Average strength of how the covered items are shown |

`score = 5 × Σ(weight × component) / Σ(weight of applicable components)`, then rounded to the nearest half point (halves round up), clamped to 0 to 5.

## Requirement rows

- **Skills.** Taken from the posting's detected skills. A skill is *nice to have* only when every mention sits under a cue such as "preferred", "nice to have", "bonus" or "a plus" within the 180 characters before it. Otherwise it is *required*.
- **Short requirement sentences.** At most four sentences of 120 characters or less that name no known skill. Sentences about degrees, enrolment, availability, duration, stipend, relocation or visas are not scored. A sentence counts as covered when at least 60% of its content words appear in the resume and at least two appear on a single resume line.
- **Eligibility.** Location works (a saved location matches, or remote is allowed and the role is remote, or the user is open to relocating). Graduation year (only when the posting names years and the user saved theirs).
- At most 12 skill rows and 4 sentence rows are produced. The interface shows the first six and offers "Show all".

## Covered, supporting line, and strength

A skill is covered when it (or a known alias) appears on a resume line, or in the resume's skills list. Two-letter names such as "Go" match case-sensitively so ordinary words do not count.

Each covered row shows **at most one** supporting resume line, trimmed to 150 characters. Lines come only from experience, projects, education and the summary. A skills list, a contact line, or a line already shown for another row is never used, so rows can be covered with no line shown.

| How it is shown | Strength |
|---|---|
| Bullet in experience or projects with a number or at least 40 characters | 1.0 |
| Shorter bullet in experience or projects | 0.75 |
| Education or summary line | 0.5 |
| Only in the skills list | 0.25 |

## Edge cases

- **No requirements detected** (no skill and no usable sentence): no score. The panel says there is nothing to score.
- **Empty resume**: every row is missing and the score is 0.
- **All covered with strong examples**: 5.
- **None covered**: 0.
- Requirements the user marks "Not right?" are stored as feedback for that posting, excluded, and the score is recomputed. They can be restored.

## Suggestions

At most five, built from fixed templates. Every suggestion that names a skill or requirement the resume does not already show ends with "Add this only if you genuinely have it." Nothing says the user has experience they have not stated.

## Known limits

- Posting skills come from the existing extractor, whose skill F1 is only about 60% (see `eval/M4_REPORT.md`). Skills mentioned in company-description text can appear as requirements. "Not right?" exists for this.
- Matching is lexical and alias-based. A resume that describes a skill without naming it will show as missing.
- Required versus nice-to-have uses local wording cues and can be wrong on unstructured text.
