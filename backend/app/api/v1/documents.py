from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.auth import get_current_user
from app.core.public_errors import safe_document_error_message
from app.db.session import get_db
from app.models.document import Document
from app.models.chunk import Chunk
from app.models.topic import Topic
from app.models.user import User
from app.schemas.document import DocumentDetailOut, DocumentOut, TopicOut
from app.services.document_service import create_document_record, process_document_background

router = APIRouter(prefix="/documents", tags=["documents"])

MAX_PDF_SIZE_BYTES = 25 * 1024 * 1024


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str | None = Form(default=None, max_length=255),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    filename = file.filename or "document.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only PDF files are supported.")

    try:
        # Read at most one byte over the limit so an oversized upload cannot exhaust memory.
        file_bytes = await file.read(MAX_PDF_SIZE_BYTES + 1)
    finally:
        await file.close()

    if len(file_bytes) > MAX_PDF_SIZE_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="PDF exceeds the 25 MB limit.")
    if not file_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    document = await create_document_record(
        db,
        user_id=current_user.id,
        filename=filename,
        title=title,
    )
    background_tasks.add_task(process_document_background, document.id, file_bytes)
    return DocumentOut.model_validate(document)


@router.get("", response_model=list[DocumentOut])
async def list_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DocumentOut]:
    result = await db.execute(
        select(Document)
        .where(Document.user_id == current_user.id)
        .order_by(Document.created_at.desc())
    )
    return [DocumentOut.model_validate(document) for document in result.scalars().all()]


@router.get("/{doc_id}", response_model=DocumentDetailOut)
async def get_document(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentDetailOut:
    result = await db.execute(
        select(Document)
        .options(selectinload(Document.topics))
        .where(Document.id == doc_id, Document.user_id == current_user.id)
    )
    document = result.scalar_one_or_none()
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return DocumentDetailOut.model_validate(document)


@router.get("/{doc_id}/stats")
async def get_document_stats(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int | str | None]:
    result = await db.execute(
        select(Document).where(Document.id == doc_id, Document.user_id == current_user.id)
    )
    document = result.scalar_one_or_none()
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    counts = await db.execute(
        select(func.count(Chunk.id), func.count(Chunk.embedding)).where(
            Chunk.document_id == doc_id
        )
    )
    actual_chunks, embedded_chunks = counts.one()
    return {
        "document_id": document.id,
        "title": document.title,
        "status": document.status,
        "page_count": document.page_count,
        "chunk_count": document.chunk_count,
        "actual_chunks": actual_chunks,
        "embedded_chunks": embedded_chunks,
        "error_message": safe_document_error_message(document.error_message),
    }


@router.get("/{doc_id}/topics", response_model=list[TopicOut])
async def get_document_topics(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TopicOut]:
    document_check = await db.execute(
        select(Document.id).where(Document.id == doc_id, Document.user_id == current_user.id)
    )
    if document_check.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    result = await db.execute(
        select(Topic).where(Topic.document_id == doc_id).order_by(Topic.id.asc())
    )
    return [TopicOut.model_validate(topic) for topic in result.scalars().all()]


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    result = await db.execute(
        select(Document).where(Document.id == doc_id, Document.user_id == current_user.id)
    )
    document = result.scalar_one_or_none()
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    await db.delete(document)
    await db.commit()
