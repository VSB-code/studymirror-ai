import asyncio
import logging
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.embeddings.embedder import embed_texts
from app.ai.ingestion.chunker import chunk_pages
from app.ai.ingestion.pdf_parser import extract_pages_from_bytes
from app.core.config import settings
from app.core.public_errors import safe_document_error_message
from app.db.session import AsyncSessionLocal
from app.learning.topic_analyzer import assign_chunks_to_topics, extract_topics
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.topic import Topic

logger = logging.getLogger(__name__)


def clean_topic_name(name: str) -> str:
    name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
    name = re.sub(r"\s+", " ", name).strip()
    aliases = {
        "Code Division Multiple Access": "Code Division Multiple Access (CDMA)",
        "Time Division Multiple Access": "Time Division Multiple Access (TDMA)",
        "Carrier Sense Multiple Access": "Carrier Sense Multiple Access (CSMA)",
    }
    return aliases.get(name, name)


async def create_document_record(
    db: AsyncSession,
    *,
    user_id: int,
    filename: str,
    title: str | None = None,
) -> Document:
    clean_filename = filename.replace("\x00", "").strip()[:255] or "document.pdf"
    clean_title = (title or filename.rsplit(".", 1)[0]).replace("\x00", "").strip()[:255]
    document = Document(
        user_id=user_id,
        title=clean_title or "Untitled PDF",
        filename=clean_filename,
        status="processing",
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)
    return document


async def _mark_document_failed(db: AsyncSession, document_id: int, message: str) -> None:
    result = await db.execute(select(Document).where(Document.id == document_id))
    failed_document = result.scalar_one_or_none()
    if failed_document is None:
        return
    failed_document.status = "failed"
    safe_message = safe_document_error_message(message)
    failed_document.error_message = (safe_message or "PDF indexing failed.")[:500]
    await db.commit()


async def process_document_background(document_id: int, file_bytes: bytes) -> None:
    """Index a PDF using a separate database session after the upload response."""
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Document).where(Document.id == document_id))
        document = result.scalar_one_or_none()
        if document is None:
            return
        document_title = document.title

        try:
            # Release the read transaction before PDF parsing and remote Gemini requests.
            await db.commit()
            total_pages, pages = await asyncio.to_thread(extract_pages_from_bytes, file_bytes)
            if not pages:
                await _mark_document_failed(
                    db,
                    document_id,
                    "No selectable text found in this PDF. Upload a text-based PDF.",
                )
                return

            chunk_payloads = await asyncio.to_thread(chunk_pages, pages)
            if not chunk_payloads:
                await _mark_document_failed(
                    db, document_id, "Document produced zero indexable text chunks."
                )
                return

            logger.info(
                "Document %s extracted %s text pages into %s chunks",
                document_id,
                total_pages,
                len(chunk_payloads),
            )

            extracted_topics, chunk_embeddings = await asyncio.gather(
                extract_topics(document_title, chunk_payloads),
                embed_texts(
                    [chunk.content for chunk in chunk_payloads],
                    task_type="RETRIEVAL_DOCUMENT",
                ),
            )
            if len(chunk_embeddings) != len(chunk_payloads):
                raise ValueError("Embedding count did not match the number of document chunks")
            logger.info(
                "Document %s received %s embeddings (batch size %s, concurrency %s)",
                document_id,
                len(chunk_embeddings),
                settings.EMBED_BATCH_SIZE,
                settings.EMBED_CONCURRENCY,
            )

            result = await db.execute(select(Document).where(Document.id == document_id))
            document = result.scalar_one_or_none()
            if document is None:
                return

            topic_rows = [
                Topic(
                    document_id=document.id,
                    name=clean_topic_name(topic.name)[:200],
                    summary=topic.summary,
                )
                for topic in extracted_topics
            ]
            db.add_all(topic_rows)
            await db.flush()

            topic_indices = await assign_chunks_to_topics(extracted_topics, chunk_embeddings)
            if len(topic_indices) != len(chunk_payloads):
                raise ValueError("Topic assignment count did not match the number of chunks")

            chunk_rows: list[Chunk] = []
            for payload, embedding, topic_index in zip(
                chunk_payloads, chunk_embeddings, topic_indices
            ):
                if topic_index < 0 or topic_index >= len(topic_rows):
                    raise ValueError(f"Invalid topic index returned for chunk: {topic_index}")
                chunk_rows.append(
                    Chunk(
                        document_id=document.id,
                        topic_id=topic_rows[topic_index].id,
                        page_number=payload.page_number,
                        chunk_index=payload.chunk_index,
                        content=payload.content,
                        embedding=embedding,
                        embedding_profile=settings.embedding_profile,
                    )
                )

            db.add_all(chunk_rows)
            document.page_count = total_pages
            document.chunk_count = len(chunk_rows)
            document.status = "ready"
            document.error_message = None
            await db.commit()
            logger.info(
                "Document %s is ready with %s stored chunks",
                document_id,
                len(chunk_rows),
            )
        except Exception as exc:
            logger.exception("Failed processing document %s", document_id)
            await db.rollback()
            try:
                await _mark_document_failed(db, document_id, str(exc))
            except Exception:
                await db.rollback()
                logger.exception("Could not store failure status for document %s", document_id)
