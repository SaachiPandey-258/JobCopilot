"""Tests for ranking metrics and insufficient-label reporting."""

import csv
import math
from pathlib import Path

import pytest

from app.retrieval.evaluation import evaluate, render_markdown


def _write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_evaluation_reports_metrics_and_warns_for_small_label_sets(tmp_path: Path) -> None:
    labels_path = tmp_path / "labels.csv"
    runs_path = tmp_path / "runs.csv"
    _write_csv(
        labels_path,
        ["split", "source_type", "query_id", "document_id", "relevance"],
        [
            {
                "split": "train",
                "source_type": "resume",
                "query_id": "q1",
                "document_id": "weak",
                "relevance": "0",
            },
            {
                "split": "train",
                "source_type": "resume",
                "query_id": "q1",
                "document_id": "strong",
                "relevance": "3",
            },
        ],
    )
    _write_csv(
        runs_path,
        ["split", "source_type", "query_id", "strategy", "document_id", "score"],
        [
            {
                "split": "train",
                "source_type": "resume",
                "query_id": "q1",
                "strategy": "keyword",
                "document_id": "weak",
                "score": "0.9",
            },
            {
                "split": "train",
                "source_type": "resume",
                "query_id": "q1",
                "strategy": "keyword",
                "document_id": "strong",
                "score": "0.8",
            },
        ],
    )

    report = evaluate(labels_path, runs_path)
    train = report["metrics"]["train"]
    metrics = train["metrics_by_source_and_strategy"]["resume"]["keyword"]

    assert train["queries"] == 1
    assert train["relevant_judgments"] == 1
    assert not train["enough_labels_for_conclusion"]
    assert metrics["hit@1"] == 0
    assert metrics["hit@3"] == 1
    assert metrics["mrr"] == pytest.approx(0.5)
    assert metrics["ndcg@5"] == pytest.approx(1 / math.log2(3))
    assert "too small to draw a reliable conclusion" in render_markdown(report)
    assert report["metrics"]["held_out"]["queries"] == 0


def test_evaluation_rejects_invalid_relevance_values(tmp_path: Path) -> None:
    labels_path = tmp_path / "labels.csv"
    runs_path = tmp_path / "runs.csv"
    _write_csv(
        labels_path,
        ["split", "source_type", "query_id", "document_id", "relevance"],
        [
            {
                "split": "train",
                "source_type": "resume",
                "query_id": "q1",
                "document_id": "chunk",
                "relevance": "4",
            }
        ],
    )
    _write_csv(
        runs_path,
        ["split", "source_type", "query_id", "strategy", "document_id", "score"],
        [],
    )

    with pytest.raises(ValueError, match="0 to 3"):
        evaluate(labels_path, runs_path)
