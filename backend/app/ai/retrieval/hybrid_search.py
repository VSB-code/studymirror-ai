from dataclasses import dataclass
import logging

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.retrieval.keyword_search import search_by_keyword
from app.ai.retrieval.vector_search import search_by_vector
from app.models.chunk import Chunk

logger = logging.getLogger(__name__)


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
    query_embedding: list[float] | None,
    candidate_limit: int = 12,
    rrf_k: int = 60,
) -> list[ScoredChunk]:
    if candidate_limit < 1:
        return []
    if rrf_k < 1:
        raise ValueError("rrf_k must be greater than zero")

    # AsyncSession is not concurrency-safe, so run each retrieval query in sequence.
    errors: list[Exception] = []
    vector_hits: list[tuple[Chunk, float]] = []
    keyword_hits: list[tuple[Chunk, float]] = []

    if query_embedding:
        try:
            vector_hits = await search_by_vector(
                db,
                document_id=document_id,
                query_embedding=query_embedding,
                limit=candidate_limit,
            )
        except SQLAlchemyError as exc:
            errors.append(exc)
            await db.rollback()
            logger.warning("Vector retrieval failed for a document; continuing with keyword search")

    # Copy the small fields used by RAG before another query can fail and roll back
    # the session, which would expire ORM-loaded Chunk instances.
    vector_hits = [(_snapshot_chunk(chunk), score) for chunk, score in vector_hits]

    try:
        keyword_hits = await search_by_keyword(
            db,
            document_id=document_id,
            query=query,
            limit=candidate_limit,
        )
    except SQLAlchemyError as exc:
        errors.append(exc)
        await db.rollback()
        logger.warning("Keyword retrieval failed for a document")

    if errors and not vector_hits and not keyword_hits:
        raise RuntimeError("All available retrieval methods failed") from errors[-1]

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


def _snapshot_chunk(chunk: Chunk) -> Chunk:
    """Keep retrieved text usable if a later fallback query rolls back the session."""
    return Chunk(
        id=chunk.id,
        document_id=chunk.document_id,
        topic_id=chunk.topic_id,
        page_number=chunk.page_number,
        chunk_index=chunk.chunk_index,
        content=chunk.content,
    )
