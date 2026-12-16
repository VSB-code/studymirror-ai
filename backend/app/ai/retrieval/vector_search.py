from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.chunk import Chunk


async def search_by_vector(
    db: AsyncSession,
    *,
    document_id: int,
    query_embedding: list[float],
    limit: int = 12,
) -> list[tuple[Chunk, float]]:
    if limit < 1:
        return []
    if not query_embedding:
        return []

    distance = Chunk.embedding.cosine_distance(query_embedding).label("distance")
    statement = (
        select(Chunk, distance)
        .where(
            Chunk.document_id == document_id,
            Chunk.embedding.is_not(None),
            Chunk.embedding_profile == settings.embedding_profile,
        )
        .order_by(distance.asc())
        .limit(limit)
    )
    rows = (await db.execute(statement)).all()
    return [
        (row[0], 1.0 - float(row[1]))
        for row in rows
        if row[1] is not None
    ]
