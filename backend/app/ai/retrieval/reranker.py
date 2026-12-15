from app.ai.retrieval.hybrid_search import ScoredChunk


def rerank_and_dedupe(candidates: list[ScoredChunk], top_k: int = 5) -> list[ScoredChunk]:
    if top_k < 1:
        return []

    selected: list[ScoredChunk] = []
    seen_prefixes: set[str] = set()
    for item in candidates:
        normalized = " ".join(item.chunk.content.lower().split())
        prefix = normalized[:120]
        if prefix in seen_prefixes:
            continue
        seen_prefixes.add(prefix)
        selected.append(item)
        if len(selected) >= top_k:
            break
    return selected
