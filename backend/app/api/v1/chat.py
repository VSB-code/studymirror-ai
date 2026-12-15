from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.rag_pipeline import run_rag_pipeline
from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models.conversation import Conversation, Message
from app.models.document import Document
from app.models.user import User
from app.schemas.chat import ChatAskRequest, ChatAskResponse, CitationOut, MessageOut

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/ask", response_model=ChatAskResponse)
async def ask_question(
    payload: ChatAskRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatAskResponse:
    document_result = await db.execute(
        select(Document).where(
            Document.id == payload.document_id,
            Document.user_id == current_user.id,
        )
    )
    document = document_result.scalar_one_or_none()
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if document.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Document is currently '{document.status}'. Wait until status is 'ready'.",
        )

    conversation: Conversation | None = None
    if payload.conversation_id is not None:
        conversation_result = await db.execute(
            select(Conversation).where(
                Conversation.id == payload.conversation_id,
                Conversation.user_id == current_user.id,
                Conversation.document_id == document.id,
            )
        )
        conversation = conversation_result.scalar_one_or_none()
        if conversation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found.",
            )
    else:
        conversation = Conversation(
            user_id=current_user.id,
            document_id=document.id,
            title=payload.question[:80],
        )
        db.add(conversation)
        await db.flush()

    assert conversation is not None
    user_message = Message(
        conversation_id=conversation.id,
        role="user",
        content=payload.question,
    )
    db.add(user_message)
    await db.flush()

    answer, citations = await run_rag_pipeline(
        db,
        document_id=document.id,
        question=payload.question,
        simplify=(
            payload.simplify
            if payload.simplify is not None
            else current_user.explanation_style == "simplified"
        ),
    )
    assistant_message = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=answer,
        citations=citations,
    )
    db.add(assistant_message)
    await db.commit()

    return ChatAskResponse(
        conversation_id=conversation.id,
        answer=answer,
        citations=[CitationOut.model_validate(citation) for citation in citations],
    )


@router.get("/history/{doc_id}", response_model=list[MessageOut])
async def get_document_chat_history(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MessageOut]:
    conversation_result = await db.execute(
        select(Conversation)
        .where(
            Conversation.document_id == doc_id,
            Conversation.user_id == current_user.id,
        )
        .order_by(Conversation.created_at.desc())
        .limit(1)
    )
    conversation = conversation_result.scalar_one_or_none()
    if conversation is None:
        return []

    message_result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.asc())
    )
    return [
        MessageOut(
            id=message.id,
            conversation_id=message.conversation_id,
            role=message.role,
            content=message.content,
            citations=[CitationOut.model_validate(item) for item in (message.citations or [])],
            created_at=message.created_at,
        )
        for message in message_result.scalars().all()
    ]
