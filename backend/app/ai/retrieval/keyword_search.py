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
        select(Chunk, rank)
        .where(
            Chunk.document_id == document_id,
            text_vector.op("@@")(text_query),
        )
        .order_by(rank.desc())
        .limit(limit)
    )
    rows = (await db.execute(statement)).all()
    return [(row[0], float(row[1])) for row in rows]
