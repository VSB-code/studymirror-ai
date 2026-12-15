from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.retrieval.keyword_search import search_by_keyword
from app.ai.retrieval.vector_search import search_by_vector
from app.models.chunk import Chunk


@dataclass
class ScoredChunk:
    chunk: Chunk
    rrf_score: float
    vector_similarity: float


async def hybrid_rrf_search(
    db: AsyncSession,
    *,
    document_id: int,
    query: str,
    query_embedding: list[float],
    candidate_limit: int = 12,
    rrf_k: int = 60,
) -> list[ScoredChunk]:
    if candidate_limit < 1:
        return []
    if rrf_k < 1:
        raise ValueError("rrf_k must be greater than zero")

    # AsyncSession is not concurrency-safe, so run each retrieval query in sequence.
    vector_hits = await search_by_vector(
        db,
        document_id=document_id,
        query_embedding=query_embedding,
        limit=candidate_limit,
    )
    keyword_hits = await search_by_keyword(
        db,
        document_id=document_id,
        query=query,
        limit=candidate_limit,
    )

    chunk_map: dict[int, Chunk] = {}
    rrf_scores: dict[int, float] = {}
    vector_scores: dict[int, float] = {}

    for rank, (chunk, similarity) in enumerate(vector_hits, start=1):
        chunk_map[chunk.id] = chunk
        vector_scores[chunk.id] = similarity
        rrf_scores[chunk.id] = rrf_scores.get(chunk.id, 0.0) + 1.0 / (rrf_k + rank)

    for rank, (chunk, _keyword_rank) in enumerate(keyword_hits, start=1):
        chunk_map[chunk.id] = chunk
        rrf_scores[chunk.id] = rrf_scores.get(chunk.id, 0.0) + 1.0 / (rrf_k + rank)

    fused = [
        ScoredChunk(
            chunk=chunk_map[chunk_id],
            rrf_score=score,
            vector_similarity=vector_scores.get(chunk_id, 0.0),
        )
        for chunk_id, score in rrf_scores.items()
    ]
    fused.sort(key=lambda item: item.rrf_score, reverse=True)
    return fused
