from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models.quiz import Quiz
from app.models.topic import Topic
from app.models.user import User
from app.schemas.quiz import (
    QuestionOut,
    QuizAttemptRequest,
    QuizAttemptResponse,
    QuizOut,
    QuizSummaryOut,
)
from app.services.quiz_service import generate_quiz_for_document, submit_quiz_attempt

router = APIRouter(prefix="/quiz", tags=["quiz"])


@router.post("/generate/{doc_id}", response_model=QuizOut)
async def generate_quiz(
    doc_id: int,
    num_questions: int = Query(default=5, ge=3, le=10),
    weak_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await generate_quiz_for_document(
        db,
        user_id=current_user.id,
        document_id=doc_id,
        num_questions=num_questions,
        weak_only=weak_only,
    )


@router.get("/document/{doc_id}", response_model=list[QuizSummaryOut])
async def list_document_quizzes(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Quiz)
        .options(selectinload(Quiz.questions))
        .where(Quiz.document_id == doc_id, Quiz.user_id == current_user.id)
        .order_by(Quiz.created_at.desc())
    )
    quizzes = res.scalars().all()
    return [
        QuizSummaryOut(
            id=q.id,
            document_id=q.document_id,
            title=q.title,
            question_count=len(q.questions),
            created_at=q.created_at,
        )
        for q in quizzes
    ]


@router.get("/{quiz_id}", response_model=QuizOut)
async def get_quiz(
    quiz_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Quiz)
        .options(selectinload(Quiz.questions))
        .where(Quiz.id == quiz_id, Quiz.user_id == current_user.id)
    )
    quiz = res.scalar_one_or_none()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")

    topic_res = await db.execute(select(Topic).where(Topic.document_id == quiz.document_id))
    topic_map = {t.id: t.name for t in topic_res.scalars().all()}

    return QuizOut(
        id=quiz.id,
        document_id=quiz.document_id,
        title=quiz.title,
        created_at=quiz.created_at,
        questions=[
            QuestionOut(
                id=q.id,
                topic_id=q.topic_id,
                topic_name=topic_map.get(q.topic_id, "General") if q.topic_id else "General",
                prompt=q.prompt,
                options=q.options,
                source_page=q.source_page,
            )
            for q in quiz.questions
        ],
    )


@router.post("/attempt", response_model=QuizAttemptResponse)
async def attempt_quiz(
    payload: QuizAttemptRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await submit_quiz_attempt(db, user_id=current_user.id, payload=payload)
