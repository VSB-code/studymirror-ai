import json
from pathlib import Path
from typing import Any

from app.ai.evaluation.metrics import citation_accuracy, faithfulness_from_annotations, retrieval_metrics


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def evaluate_run(
    dataset: list[dict[str, Any]], predictions: list[dict[str, Any]], *, k: int = 5
) -> dict[str, float | None]:
    by_case = {row["case_id"]: row for row in predictions}
    retrieval_rows: list[dict[str, float]] = []
    citation_scores: list[float] = []
    faithfulness_scores: list[float] = []
    refusal_scores: list[float] = []

    for case in dataset:
        prediction = by_case.get(case["case_id"])
        if prediction is None:
            continue
        retrieval_rows.append(
            retrieval_metrics(
                set(case["relevant_chunk_ids"]),
                list(prediction.get("ranked_ids", [])),
                k=k,
            )
        )
        if "cited_pages" in prediction:
            citation_scores.append(
                citation_accuracy(
                    list(prediction["cited_pages"]), set(case["supported_pages"])
                )
            )
        if "claim_support" in prediction:
            faithfulness_scores.append(
                faithfulness_from_annotations(list(prediction["claim_support"]))
            )
        if "refused" in prediction and "expected_refusal" in case:
            refusal_scores.append(float(bool(prediction["refused"]) == bool(case["expected_refusal"])))

    metric_names = [f"recall@{k}", f"precision@{k}", "mrr", f"ndcg@{k}"]
    result: dict[str, float | None] = {
        name: (
            sum(row[name] for row in retrieval_rows) / len(retrieval_rows)
            if retrieval_rows
            else None
        )
        for name in metric_names
    }
    result["faithfulness"] = sum(faithfulness_scores) / len(faithfulness_scores) if faithfulness_scores else None
    result["citation_accuracy"] = sum(citation_scores) / len(citation_scores) if citation_scores else None
    result["no_answer_accuracy"] = sum(refusal_scores) / len(refusal_scores) if refusal_scores else None
    result["cases_scored"] = float(len(retrieval_rows))
    return result


def compare_runs(
    dataset_path: Path, before_path: Path, after_path: Path, *, k: int = 5
) -> dict[str, dict[str, float | None]]:
    dataset = read_jsonl(dataset_path)
    return {
        "before": evaluate_run(dataset, read_jsonl(before_path), k=k),
        "after": evaluate_run(dataset, read_jsonl(after_path), k=k),
    }
