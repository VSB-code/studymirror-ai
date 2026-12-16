from sqlalchemy import func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chunk import Chunk

_ENGLISH_CONFIG = literal_column("'english'")


async def search_by_keyword(
    db: AsyncSession,
    *,
    document_id: int,
    query: str,
    limit: int = 12,
) -> list[tuple[Chunk, float]]:
    clean_query = query.strip()
    if not clean_query or limit < 1:
        return []

    text_vector = func.to_tsvector(_ENGLISH_CONFIG, Chunk.content)
    text_query = func.websearch_to_tsquery(_ENGLISH_CONFIG, clean_query)
    rank = func.ts_rank_cd(text_vector, text_query).label("rank")

    statement = (
        # Select only columns present in the baseline chunks table. This lets
        # keyword retrieval keep working when the optional embedding-profile
        # migration is missing or vector retrieval is unavailable.
        select(
            Chunk.id,
            Chunk.document_id,
            Chunk.topic_id,
            Chunk.page_number,
            Chunk.chunk_index,
            Chunk.content,
            rank,
        )
        .where(
            Chunk.document_id == document_id,
            text_vector.op("@@")(text_query),
        )
        .order_by(rank.desc())
        .limit(limit)
    )
    rows = (await db.execute(statement)).all()
    return [
        (
            Chunk(
                id=row.id,
                document_id=row.document_id,
                topic_id=row.topic_id,
                page_number=row.page_number,
                chunk_index=row.chunk_index,
                content=row.content,
            ),
            float(row.rank),
        )
        for row in rows
    ]
