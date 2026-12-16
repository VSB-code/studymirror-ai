"""Rebuild legacy or stale chunk embeddings for the configured profile.

Run explicitly with ``python -m app.scripts.reindex_embeddings`` after applying
the embedding-profile migration. This calls the configured embedding provider.
"""

import asyncio
import logging

from sqlalchemy import or_, select

from app.ai.embeddings.embedder import embed_texts
from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.chunk import Chunk

logger = logging.getLogger(__name__)
REINDEX_BATCH_SIZE = 32


async def reindex_embeddings() -> int:
    updated_count = 0
    last_id = 0
    async with AsyncSessionLocal() as db:
        while True:
            result = await db.execute(
                select(Chunk)
                .where(
                    Chunk.id > last_id,
                    or_(
                        Chunk.embedding_profile.is_(None),
                        Chunk.embedding_profile != settings.embedding_profile,
                    ),
                )
                .order_by(Chunk.id.asc())
                .limit(REINDEX_BATCH_SIZE)
            )
            chunks = list(result.scalars().all())
            if not chunks:
                break

            vectors = await embed_texts(
                [chunk.content for chunk in chunks],
                task_type="RETRIEVAL_DOCUMENT",
            )
            if len(vectors) != len(chunks):
                raise RuntimeError("Embedding count did not match the selected chunk count")

            for chunk, vector in zip(chunks, vectors):
                chunk.embedding = vector
                chunk.embedding_profile = settings.embedding_profile
            last_id = chunks[-1].id
            await db.commit()
            updated_count += len(chunks)
            logger.info("Reindexed %s chunks for embedding profile %s", updated_count, settings.embedding_profile)

    return updated_count


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(f"Updated {asyncio.run(reindex_embeddings())} chunk embeddings.")
