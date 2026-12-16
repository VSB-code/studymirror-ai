from math import log2


def retrieval_metrics(
    relevant_ids: set[str], ranked_ids: list[str], *, k: int = 5
) -> dict[str, float]:
    """Compute standard retrieval metrics for one labeled query."""
    if k < 1:
        raise ValueError("k must be greater than zero")
    ranked = ranked_ids[:k]
    hits = [chunk_id for chunk_id in ranked if chunk_id in relevant_ids]
    recall = len(set(hits)) / len(relevant_ids) if relevant_ids else 1.0
    precision = len(set(hits)) / k
    reciprocal_rank = next(
        (1.0 / rank for rank, chunk_id in enumerate(ranked, start=1) if chunk_id in relevant_ids),
        0.0,
    )
    dcg = 0.0
    seen_relevant: set[str] = set()
    for rank, chunk_id in enumerate(ranked, start=1):
        if chunk_id in relevant_ids and chunk_id not in seen_relevant:
            dcg += 1.0 / log2(rank + 1)
            seen_relevant.add(chunk_id)
    ideal_hits = min(len(relevant_ids), k)
    idcg = sum(1.0 / log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return {
        f"recall@{k}": recall,
        f"precision@{k}": precision,
        "mrr": reciprocal_rank,
        f"ndcg@{k}": dcg / idcg if idcg else 1.0,
    }


def faithfulness_from_annotations(claim_support: list[bool]) -> float:
    """Return supported-claim ratio from human or controlled-model annotations."""
    return sum(claim_support) / len(claim_support) if claim_support else 1.0


def citation_accuracy(cited_pages: list[int], supported_pages: set[int]) -> float:
    """Return the share of emitted page citations backed by labeled evidence."""
    if not cited_pages:
        return 1.0 if not supported_pages else 0.0
    return sum(page in supported_pages for page in cited_pages) / len(cited_pages)
