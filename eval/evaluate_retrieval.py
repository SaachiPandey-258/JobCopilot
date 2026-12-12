"""Write Hit@k, MRR, and nDCG metrics from private labeled retrieval CSVs."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LABELS_PATH = ROOT / "private" / "m7_labels.csv"
RUNS_PATH = ROOT / "private" / "m7_runs.csv"
REPORT_JSON = ROOT / "m7_report.json"
REPORT_MD = ROOT / "M7_REPORT.md"


def main() -> None:
    sys.path.insert(0, str(ROOT.parent / "api"))
    from app.retrieval.evaluation import evaluate, render_markdown

    report = evaluate(LABELS_PATH, RUNS_PATH)
    REPORT_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(report)
    REPORT_MD.write_text(markdown, encoding="utf-8")
    print(markdown)


if __name__ == "__main__":
    main()
