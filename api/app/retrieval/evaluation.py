"""Metrics for recorded M7 retrieval runs and human relevance judgments."""

import csv
import math
from collections import defaultdict
from pathlib import Path
from typing import TypedDict

STRATEGIES = ("keyword", "dense", "hybrid")
SPLITS = ("train", "held_out")
MINIMUM_QUERIES_PER_SPLIT = 10
MINIMUM_RELEVANT_JUDGMENTS_PER_SPLIT = 10


class Judgment(TypedDict):
    split: str
    source_type: str
    query_id: str
    document_id: str
    relevance: int


class Run(TypedDict):
    split: str
    source_type: str
    query_id: str
    strategy: str
    document_id: str
    score: float


MetricValues = dict[str, float | None]
StrategyMetrics = dict[str, MetricValues]
SourceMetrics = dict[str, StrategyMetrics]


class SplitMetrics(TypedDict):
    queries: int
    relevant_judgments: int
    enough_labels_for_conclusion: bool
    metrics_by_source_and_strategy: SourceMetrics


class EvaluationReport(TypedDict):
    labels_file: str
    runs_file: str
    judgment_rows: int
    queries: int
    strategies: list[str]
    metrics: dict[str, SplitMetrics]


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def _dcg(relevances: list[int], k: int) -> float:
    return math.fsum(
        (2**relevance - 1) / math.log2(rank + 1)
        for rank, relevance in enumerate(relevances[:k], start=1)
    )


def _metrics(ranked_ids: list[str], qrels: dict[str, int]) -> dict[str, float]:
    ranked_relevance = [qrels.get(document_id, 0) for document_id in ranked_ids]
    relevant = [value for value in qrels.values() if value > 0]
    reciprocal_rank = next(
        (1 / rank for rank, value in enumerate(ranked_relevance, start=1) if value > 0),
        0.0,
    )
    ideal = sorted(relevant, reverse=True)
    ndcg = _dcg(ranked_relevance, 5) / _dcg(ideal, 5) if ideal else 0.0
    return {
        "hit@1": float(any(value > 0 for value in ranked_relevance[:1])),
        "hit@3": float(any(value > 0 for value in ranked_relevance[:3])),
        "hit@5": float(any(value > 0 for value in ranked_relevance[:5])),
        "mrr": reciprocal_rank,
        "ndcg@5": ndcg,
    }


def evaluate(labels_path: Path, runs_path: Path) -> EvaluationReport:
    raw_labels = _read_csv(labels_path)
    raw_runs = _read_csv(runs_path)
    labels: list[Judgment] = []
    runs: list[Run] = []
    for row in raw_labels:
        if not row.get("relevance", "").strip():
            continue
        split = row["split"].strip()
        if split not in SPLITS:
            raise ValueError(f"Unknown evaluation split {split!r} in labels")
        relevance = int(row["relevance"])
        if not 0 <= relevance <= 3:
            raise ValueError("Relevance judgments must be integers from 0 to 3")
        labels.append(
            Judgment(
                split=split,
                source_type=row["source_type"].strip(),
                query_id=row["query_id"].strip(),
                document_id=row["document_id"].strip(),
                relevance=relevance,
            )
        )
    for row in raw_runs:
        split = row["split"].strip()
        strategy = row["strategy"].strip()
        if split not in SPLITS or strategy not in STRATEGIES:
            raise ValueError("Run rows must use train/held_out and keyword/dense/hybrid")
        runs.append(
            Run(
                split=split,
                source_type=row["source_type"].strip(),
                query_id=row["query_id"].strip(),
                strategy=strategy,
                document_id=row["document_id"].strip(),
                score=float(row["score"]),
            )
        )

    qrels: dict[tuple[str, str, str], dict[str, int]] = defaultdict(dict)
    for label in labels:
        query_key = (label["split"], label["source_type"], label["query_id"])
        qrels[query_key][label["document_id"]] = label["relevance"]
    run_groups: dict[tuple[str, str, str, str], list[Run]] = defaultdict(list)
    for run in runs:
        run_key = (run["split"], run["source_type"], run["query_id"], run["strategy"])
        run_groups[run_key].append(run)

    results: dict[str, SplitMetrics] = {}
    for split in SPLITS:
        split_queries = {key for key in qrels if key[0] == split}
        relevant_judgments = sum(
            relevance > 0
            for key, judgments in qrels.items()
            if key[0] == split
            for relevance in judgments.values()
        )
        enough_labels = (
            len(split_queries) >= MINIMUM_QUERIES_PER_SPLIT
            and relevant_judgments >= MINIMUM_RELEVANT_JUDGMENTS_PER_SPLIT
        )
        source_results: SourceMetrics = {}
        for source_type in sorted({key[1] for key in split_queries}):
            per_strategy: StrategyMetrics = {}
            source_queries = [key for key in split_queries if key[1] == source_type]
            for strategy in STRATEGIES:
                metric_rows: list[dict[str, float]] = []
                for _, _, query_id in source_queries:
                    query_runs = sorted(
                        run_groups.get((split, source_type, query_id, strategy), []),
                        key=lambda item: item["score"],
                        reverse=True,
                    )
                    metric_rows.append(
                        _metrics(
                            [item["document_id"] for item in query_runs],
                            qrels[(split, source_type, query_id)],
                        )
                    )
                per_strategy[strategy] = {
                    metric: (
                        sum(row[metric] for row in metric_rows) / len(metric_rows)
                        if metric_rows
                        else None
                    )
                    for metric in ("hit@1", "hit@3", "hit@5", "mrr", "ndcg@5")
                }
            source_results[source_type] = per_strategy
        results[split] = {
            "queries": len(split_queries),
            "relevant_judgments": relevant_judgments,
            "enough_labels_for_conclusion": enough_labels,
            "metrics_by_source_and_strategy": source_results,
        }

    return {
        "labels_file": labels_path.name,
        "runs_file": runs_path.name,
        "judgment_rows": len(labels),
        "queries": len(qrels),
        "strategies": list(STRATEGIES),
        "metrics": results,
    }


def render_markdown(report: EvaluationReport) -> str:
    lines = [
        "# M7 Retrieval Evaluation",
        "",
        "Metrics are calculated from the user's labeled CSV and recorded strategy runs. "
        "No live HTTP or hosted LLM calls are made by this evaluator.",
        "",
        f"Judgments: {report['judgment_rows']}; queries: {report['queries']}.",
        "",
    ]
    for split in SPLITS:
        details = report["metrics"][split]
        lines.extend(
            [
                f"## {split.replace('_', ' ').title()}",
                "",
                f"Queries: {details['queries']}; relevant judgments: "
                f"{details['relevant_judgments']}.",
                "",
            ]
        )
        if not details["enough_labels_for_conclusion"]:
            lines.extend(
                [
                    "The label set is too small to draw a reliable conclusion "
                    f"(minimum {MINIMUM_QUERIES_PER_SPLIT} queries and "
                    f"{MINIMUM_RELEVANT_JUDGMENTS_PER_SPLIT} relevant judgments).",
                    "",
                ]
            )
        source_metrics = details["metrics_by_source_and_strategy"]
        if not source_metrics:
            lines.extend(["No labeled retrieval queries are available.", ""])
            continue
        for source_type, strategies in source_metrics.items():
            lines.extend(
                [
                    f"### {source_type.title()} retrieval",
                    "",
                    "| Strategy | Hit@1 | Hit@3 | Hit@5 | MRR | nDCG@5 |",
                    "|---|---:|---:|---:|---:|---:|",
                ]
            )
            for strategy, values in strategies.items():
                rendered = [
                    "—" if values[metric] is None else f"{values[metric]:.3f}"
                    for metric in ("hit@1", "hit@3", "hit@5", "mrr", "ndcg@5")
                ]
                lines.append(f"| {strategy} | {' | '.join(rendered)} |")
            lines.append("")
    return "\n".join(lines)
