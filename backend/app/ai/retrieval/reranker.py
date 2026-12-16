import re

from app.ai.retrieval.hybrid_search import ScoredChunk


_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "does", "for", "from",
    "how", "i", "in", "is", "it", "of", "on", "or", "the", "to", "what",
    "when", "where", "which", "who", "why", "with",
}
MIN_VECTOR_SIMILARITY = 0.25
MIN_QUERY_OVERLAP = 0.25


def query_terms(query: str) -> set[str]:
    return {
        term
        for term in re.findall(r"\w+", query.lower(), flags=re.UNICODE)
        if len(term) > 1 and term not in _STOP_WORDS
    }


def lexical_overlap(query: str, content: str) -> float:
    terms = query_terms(query)
    if not terms:
        return 0.0
    content_terms = set(re.findall(r"\w+", content.lower(), flags=re.UNICODE))
    return len(terms & content_terms) / len(terms)


def filter_relevant_chunks(
    candidates: list[ScoredChunk], *, query: str
) -> list[ScoredChunk]:
    """Keep candidates with a minimum vector match or meaningful lexical evidence."""
    return [
        item
        for item in candidates
        if item.vector_similarity >= MIN_VECTOR_SIMILARITY
        or lexical_overlap(query, item.chunk.content) >= MIN_QUERY_OVERLAP
    ]


def rerank_and_dedupe(
    candidates: list[ScoredChunk], top_k: int = 5, *, query: str | None = None
) -> list[ScoredChunk]:
    if top_k < 1:
        return []

    ordered = candidates
    if query is not None:
        ordered = sorted(
            candidates,
            key=lambda item: (
                item.rrf_score
                + 0.02 * lexical_overlap(query, item.chunk.content)
                + 0.02 * max(0.0, item.vector_similarity)
            ),
            reverse=True,
        )

    selected: list[ScoredChunk] = []
    seen_content: set[str] = set()
    for item in ordered:
        normalized = " ".join(item.chunk.content.lower().split())
        if not normalized or normalized in seen_content:
            continue
        seen_content.add(normalized)
        selected.append(item)
        if len(selected) >= top_k:
            break
    return selected
