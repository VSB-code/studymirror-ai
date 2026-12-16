import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.rag_pipeline import run_rag_pipeline
from app.api.v1.auth import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.conversation import Conversation, Message
from app.models.document import Document
from app.models.user import User
from app.schemas.chat import ChatAskRequest, ChatAskResponse, CitationOut, MessageOut

router = APIRouter(prefix="/chat", tags=["chat"])
logger = logging.getLogger(__name__)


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

    document_id = document.id
    user_id = current_user.id
    conversation_id: int | None = None
    if payload.conversation_id is not None:
        conversation_result = await db.execute(
            select(Conversation).where(
                Conversation.id == payload.conversation_id,
                Conversation.user_id == user_id,
                Conversation.document_id == document_id,
            )
        )
        existing_conversation = conversation_result.scalar_one_or_none()
        if existing_conversation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found.",
            )
        conversation_id = existing_conversation.id

    simplify = (
        payload.simplify
        if payload.simplify is not None
        else current_user.explanation_style == "simplified"
    )
    try:
        answer, citations, provider_metadata = await asyncio.wait_for(
            run_rag_pipeline(
                db,
                document_id=document_id,
                question=payload.question,
                simplify=simplify,
            ),
            timeout=settings.RAG_REQUEST_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError as exc:
        await db.rollback()
        logger.warning("RAG request timed out for document %s", document_id)
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="PDF search took too long. Please try a more specific question.",
        ) from exc
    except HTTPException:
        await db.rollback()
        raise
    except Exception as exc:
        await db.rollback()
        logger.exception("RAG request failed for document %s", document_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PDF search is temporarily unavailable. Please try again shortly.",
        ) from exc

    if conversation_id is None:
        conversation = Conversation(
            user_id=user_id,
            document_id=document_id,
            title=payload.question[:80],
        )
        db.add(conversation)
        await db.flush()
        conversation_id = conversation.id

    assert conversation_id is not None
    db.add(
        Message(
            conversation_id=conversation_id,
            role="user",
            content=payload.question,
        )
    )
    assistant_message = Message(
        conversation_id=conversation_id,
        role="assistant",
        content=answer,
        citations=citations,
    )
    db.add(assistant_message)
    await db.commit()

    return ChatAskResponse(
        conversation_id=conversation_id,
        answer=answer,
        citations=[CitationOut.model_validate(citation) for citation in citations],
        provider_metadata=provider_metadata,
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
            status=message.status or "completed",
            created_at=message.created_at,
        )
        for message in message_result.scalars().all()
    ]



import json
from fastapi import Request
from fastapi.responses import StreamingResponse

from app.ai.generation.llm import stream_text
from app.ai.generation.prompts import build_system_instruction, format_context_blocks
from app.ai.rag_pipeline import (
    extract_verified_citations,
    get_deterministic_followups,
    retrieve_grounded_chunks,
)
from app.db.session import AsyncSessionLocal
from app.schemas.chat import ChatStreamRequest, ConversationSummaryOut


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _serialize_message(m: Message) -> MessageOut:
    return MessageOut(
        id=m.id,
        conversation_id=m.conversation_id,
        role=m.role,
        content=m.content,
        citations=[CitationOut.model_validate(c) for c in (m.citations or [])],
        status=getattr(m, "status", "completed") or "completed",
        created_at=m.created_at,
    )


async def _persist_assistant_message(
    *,
    conversation_id: int,
    content: str,
    citations: list[dict],
    status: str,
) -> None:
    async with AsyncSessionLocal() as save_db:
        save_db.add(
            Message(
                conversation_id=conversation_id,
                role="assistant",
                content=content,
                citations=citations,
                status=status,
            )
        )
        await save_db.commit()


@router.post("/stream")
async def stream_buddy_chat(
    request: Request,
    payload: ChatStreamRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """SSE streaming endpoint for 4-Mode AI Buddy (Learn/Solve/Real-Life/Test)."""
    question = payload.question.strip()
    language = payload.language or getattr(current_user, "preferred_language", "English")
    use_grounded = bool(payload.grounded and payload.document_id is not None)
    scoped_doc_id = payload.document_id if use_grounded else None

    doc: Document | None = None
    if scoped_doc_id is not None:
        doc_result = await db.execute(
            select(Document).where(
                Document.id == scoped_doc_id,
                Document.user_id == current_user.id,
            )
        )
        doc = doc_result.scalar_one_or_none()
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
        if doc.status != "ready":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Document is currently '{doc.status}'. Wait until status is 'ready'.",
            )

    document_title = doc.title if doc is not None else ""

    # Resolve or create conversation for BOTH Grounded PDF and General (document_id=None) chats
    conversation: Conversation | None = None
    if payload.conversation_id is not None:
        stmt = select(Conversation).where(
            Conversation.id == payload.conversation_id,
            Conversation.user_id == current_user.id,
        )
        if scoped_doc_id is None:
            stmt = stmt.where(Conversation.document_id.is_(None))
        else:
            stmt = stmt.where(Conversation.document_id == scoped_doc_id)
        conversation = (await db.execute(stmt)).scalar_one_or_none()

    recent_history: list[tuple[str, str]] = []
    if conversation is None:
        mode_tag = payload.mode.replace("_", " ").title()
        conversation = Conversation(
            user_id=current_user.id,
            document_id=scoped_doc_id,
            title=f"[{mode_tag}] {question[:68]}",
        )
        db.add(conversation)
        await db.flush()
    else:
        hist_res = await db.execute(
            select(Message)
            .where(
                Message.conversation_id == conversation.id,
                Message.status == "completed",
            )
            .order_by(Message.created_at.desc())
            .limit(6)
        )
        recent_history = [(m.role, m.content[:600]) for m in reversed(hist_res.scalars().all())]

    db.add(
        Message(
            conversation_id=conversation.id,
            role="user",
            content=question,
            status="completed",
        )
    )
    await db.commit()

    conv_id = conversation.id
    history_block = "\n".join(
        f"{'Student' if r == 'user' else 'AI Buddy'}: {c}" for r, c in recent_history
    )

    async def event_generator():
        yield _sse_event(
            "meta",
            {
                "conversation_id": conv_id,
                "document_id": scoped_doc_id,
                "grounded": use_grounded,
                "mode": payload.mode,
            },
        )

        retrieved_chunks = []
        answer_grounded = use_grounded
        retrieval_fallback = False
        if use_grounded and scoped_doc_id is not None:
            yield _sse_event(
                "status",
                {"stage": "retrieval", "message": "Searching your PDF and recent conversation..."},
            )
            prior_user_question = next(
                (content for role, content in reversed(recent_history) if role == "user"),
                "",
            )
            retrieval_query = question
            if len(question.split()) <= 10:
                query_parts = [f"Course material: {document_title}"]
                if prior_user_question:
                    query_parts.append(f"Previous question: {prior_user_question}")
                query_parts.append(f"Current follow-up: {question}")
                retrieval_query = "\n".join(query_parts)
            try:
                async with AsyncSessionLocal() as retrieval_db:
                    retrieved_chunks = await asyncio.wait_for(
                        retrieve_grounded_chunks(
                            retrieval_db,
                            document_id=scoped_doc_id,
                            question=retrieval_query,
                        ),
                        timeout=settings.CHAT_RETRIEVAL_TIMEOUT_SECONDS,
                    )
            except asyncio.CancelledError:
                raise
            except TimeoutError:
                retrieval_error = "PDF search timed out. Please try again or use a more specific question."
                logger.warning("Grounded retrieval timed out document_id=%s", scoped_doc_id)
                if payload.mode == "solve":
                    answer_grounded = False
                    retrieval_fallback = True
                else:
                    await _persist_assistant_message(
                        conversation_id=conv_id,
                        content=retrieval_error,
                        citations=[],
                        status="failed",
                    )
                    yield _sse_event("error", {"detail": retrieval_error, "partial": False})
                    return
            except Exception:
                retrieval_error = "I couldn't search this PDF right now. Please retry in a moment."
                logger.exception("Grounded retrieval failed document_id=%s", scoped_doc_id)
                if payload.mode == "solve":
                    answer_grounded = False
                    retrieval_fallback = True
                else:
                    await _persist_assistant_message(
                        conversation_id=conv_id,
                        content=retrieval_error,
                        citations=[],
                        status="failed",
                    )
                    yield _sse_event("error", {"detail": retrieval_error, "partial": False})
                    return

        yield _sse_event(
            "status",
            {
                "stage": "generation",
                "message": (
                    "PDF search is unavailable; solving from your question..."
                    if retrieval_fallback
                    else "Preparing your answer..."
                ),
            },
        )

        # Deterministic refusal when Grounded Mode finds zero relevant chunks
        if use_grounded and not retrieved_chunks and payload.mode != "solve":
            from app.ai.generation.prompts import NOT_FOUND_MESSAGE

            yield _sse_event("token", {"text": NOT_FOUND_MESSAGE})
            await _persist_assistant_message(
                conversation_id=conv_id,
                content=NOT_FOUND_MESSAGE,
                citations=[],
                status="completed",
            )
            yield _sse_event(
                "done",
                {
                    "conversation_id": conv_id,
                    "citations": [],
                    "status": "completed",
                    "grounded": True,
                    "follow_ups": get_deterministic_followups(
                        mode=payload.mode,
                        grounded=True,
                        citations=[],
                        is_not_found=True,
                    ),
                },
            )
            return

        system_instruction = build_system_instruction(
            simplify=payload.simplify,
            language=language,
            mode=payload.mode,
            grounded=answer_grounded,
        )

        prompt_parts: list[str] = []
        if answer_grounded:
            prompt_parts.append(f"CONTEXT:\n{format_context_blocks(retrieved_chunks)}")
        if history_block:
            prompt_parts.append(f"RECENT CONVERSATION:\n{history_block}")
        prompt_parts.append(f"STUDENT PROMPT:\n{question}")
        full_prompt = "\n\n".join(prompt_parts)

        collected: list[str] = []
        try:
            async for delta in stream_text(
                contents=full_prompt,
                system_instruction=system_instruction,
                temperature=0.15 if answer_grounded else 0.35,
                max_output_tokens=1800,
            ):
                if await request.is_disconnected():
                    raise asyncio.CancelledError()
                collected.append(delta)
                yield _sse_event("token", {"text": delta})
        except asyncio.CancelledError:
            partial = "".join(collected).strip()
            if partial:
                partial_citations = (
                    extract_verified_citations(partial, retrieved_chunks) if answer_grounded else []
                )
                await _persist_assistant_message(
                    conversation_id=conv_id,
                    content=partial,
                    citations=partial_citations,
                    status="interrupted",
                )
            return
        except Exception:
            partial = "".join(collected).strip()
            logger.exception("Stream generation failed")
            stream_error = "I couldn't complete the response. Please retry your question."
            await _persist_assistant_message(
                conversation_id=conv_id,
                content=partial or stream_error,
                citations=(
                    extract_verified_citations(partial, retrieved_chunks)
                    if (partial and answer_grounded)
                    else []
                ),
                status="interrupted" if partial else "failed",
            )
            yield _sse_event(
                "error",
                {"detail": stream_error, "partial": bool(partial)},
            )
            return

        from app.ai.generation.prompts import NOT_FOUND_MESSAGE

        final_answer = "".join(collected).strip() or NOT_FOUND_MESSAGE
        is_not_found = final_answer == NOT_FOUND_MESSAGE
        verified_citations = (
            extract_verified_citations(final_answer, retrieved_chunks)
            if (answer_grounded and not is_not_found)
            else []
        )

        await _persist_assistant_message(
            conversation_id=conv_id,
            content=final_answer,
            citations=verified_citations,
            status="completed",
        )

        yield _sse_event(
            "done",
            {
                "conversation_id": conv_id,
                "citations": verified_citations,
                "status": "completed",
                "grounded": answer_grounded,
                "follow_ups": get_deterministic_followups(
                    mode=payload.mode,
                    grounded=answer_grounded,
                    citations=verified_citations,
                    is_not_found=is_not_found,
                ),
            },
        )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/conversations", response_model=list[ConversationSummaryOut])
async def list_conversations(
    document_id: int | None = None,
    general_only: bool = False,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all conversations, optionally filtered by document or general-only."""
    stmt = select(Conversation).where(Conversation.user_id == current_user.id)
    if general_only:
        stmt = stmt.where(Conversation.document_id.is_(None))
    elif document_id is not None:
        stmt = stmt.where(Conversation.document_id == document_id)

    result = await db.execute(stmt.order_by(Conversation.created_at.desc()).limit(25))
    return [ConversationSummaryOut.model_validate(c) for c in result.scalars().all()]


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageOut])
async def get_conversation_messages(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Load any past conversation by ID."""
    conv = (
        await db.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    msg_res = await db.execute(
        select(Message)
        .where(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
    )
    return [_serialize_message(m) for m in msg_res.scalars().all()]
