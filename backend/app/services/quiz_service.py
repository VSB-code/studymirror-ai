from collections import defaultdict
from datetime import date
from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai.generation.llm import generate_structured
from app.core.config import settings
from app.learning.revision_planner import build_and_save_sprint_plan
from app.learning.weakness_engine import update_topic_progress
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.learning_progress import LearningProgress, RevisionPlan
from app.models.quiz import Answer, Question, Quiz, QuizAttempt
from app.models.topic import Topic
from app.schemas.quiz import (
    GradedQuestionOut,
    QuestionOut,
    QuizAttemptRequest,
    QuizAttemptResponse,
    QuizOut,
    WeakTopicOut,
)


class GeneratedMCQ(BaseModel):
    topic_id: int = Field(description="Exact integer TOPIC_ID from the provided context")
    prompt: str = Field(description="Clear exam-style multiple choice question")
    options: list[str] = Field(description="Exactly 4 options prefixed with A., B., C., D.")
    correct_answer: str = Field(description="Single uppercase letter: A, B, C, or D")
    explanation: str = Field(description="Brief explanation grounded in the chunk")
    source_page: int = Field(description="Exact PAGE number where the answer appears")


class GeneratedQuizSchema(BaseModel):
    title: str = Field(description="Short quiz title based on the material")
    questions: list[GeneratedMCQ]


def _select_balanced_chunks(chunks: list[Chunk], max_chunks: int = 15) -> list[Chunk]:
    by_topic: dict[int | None, list[Chunk]] = defaultdict(list)
    for c in chunks:
        by_topic[c.topic_id].append(c)

    selected: list[Chunk] = []
    topic_keys = list(by_topic.keys())
    round_idx = 0
    while len(selected) < max_chunks:
        added_this_round = False
        for key in topic_keys:
            bucket = by_topic[key]
            if round_idx < len(bucket):
                selected.append(bucket[round_idx])
                added_this_round = True
                if len(selected) >= max_chunks:
                    break
        if not added_this_round:
            break
        round_idx += 1
    return selected


def _normalize_option_letter(raw: str) -> str:
    cleaned = raw.strip().upper()
    for letter in ("A", "B", "C", "D"):
        if cleaned.startswith(letter):
            return letter
    return "A"


def _normalize_options(options: list[str]) -> list[str]:
    prefixes = ("A.", "B.", "C.", "D.")
    trimmed = [opt.strip() for opt in options if opt.strip()][:4]
    while len(trimmed) < 4:
        trimmed.append(f"{prefixes[len(trimmed)]} None of the above")
    normalized: list[str] = []
    for idx, opt in enumerate(trimmed):
        prefix = prefixes[idx]
        if opt.upper().startswith((f"{prefix[0]}.", f"{prefix[0]})")):
            normalized.append(opt)
        else:
            normalized.append(f"{prefix} {opt}")
    return normalized


async def generate_quiz_for_document(
    db: AsyncSession,
    *,
    user_id: int,
    document_id: int,
    num_questions: int = 5,
    weak_only: bool = False,
) -> QuizOut:
    doc_res = await db.execute(
        select(Document)
        .options(selectinload(Document.topics))
        .where(Document.id == document_id, Document.user_id == user_id)
    )
    doc = doc_res.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    if doc.status != "ready":
        raise HTTPException(status_code=400, detail="Document is not ready for quizzing yet.")

    weak_topic_ids: set[int] = set()
    if weak_only:
        weak_res = await db.execute(
            select(LearningProgress.topic_id).where(
                LearningProgress.user_id == user_id,
                LearningProgress.document_id == doc.id,
                LearningProgress.is_weak.is_(True),
            )
        )
        weak_topic_ids = set(weak_res.scalars().all())
        if not weak_topic_ids:
            raise HTTPException(
                status_code=400,
                detail="There are no weak topics to drill right now.",
            )

    chunk_statement = select(Chunk).where(Chunk.document_id == doc.id)
    if weak_only:
        chunk_statement = chunk_statement.where(Chunk.topic_id.in_(weak_topic_ids))
    chunk_res = await db.execute(chunk_statement.order_by(Chunk.chunk_index.asc()))
    all_chunks = list(chunk_res.scalars().all())
    if not all_chunks:
        detail = (
            "Weak topics have no indexed chunks to drill."
            if weak_only
            else "Document has no indexed chunks."
        )
        raise HTTPException(status_code=400, detail=detail)

    sampled_chunks = _select_balanced_chunks(all_chunks, max_chunks=15)
    target_topics = [
        topic for topic in doc.topics if not weak_only or topic.id in weak_topic_ids
    ]
    topic_map = {topic.id: topic.name for topic in target_topics}
    fallback_topic_id = target_topics[0].id if target_topics else None

    topic_directory = "\n".join(
        f"- TOPIC_ID {topic.id}: {topic.name}" for topic in target_topics
    )
    context_blocks = "\n\n---\n\n".join(
        f"[TOPIC_ID: {c.topic_id or fallback_topic_id} | PAGE: {c.page_number}]\n{c.content[:900]}"
        for c in sampled_chunks
    )

    prompt = (
        f"Course Material: {doc.title}\n\n"
        f"AVAILABLE TOPICS:\n{topic_directory}\n\n"
        f"EXCERPTS:\n{context_blocks}\n\n"
        f"Generate exactly {num_questions} conceptual, exam-grade multiple choice questions "
        "spread across the available topics. Every question must be answerable solely from the excerpts."
    )
    if weak_only:
        prompt += (
            " This is a weak-topic drill: use only the weak topics and excerpts listed above; "
            "do not introduce questions from other topics."
        )

    generated = await generate_structured(
        prompt=prompt,
        response_schema=GeneratedQuizSchema,
        system_instruction=(
            "You are a university exam question writer. Produce strictly grounded MCQs with "
            "4 distinct options (A, B, C, D), one unambiguous correct answer, exact TOPIC_ID, "
            "and exact source PAGE number from the excerpts."
        ),
        model=settings.GEMINI_CHAT_MODEL,
        temperature=0.3,
    )

    if not generated.questions:
        raise HTTPException(status_code=502, detail="Failed to generate quiz questions.")

    base_title = generated.title.strip() or f"{doc.title} Diagnostic Quiz"
    quiz_title = f"Weak Topic Drill: {base_title}" if weak_only else base_title
    quiz = Quiz(
        user_id=user_id,
        document_id=doc.id,
        title=quiz_title[:200],
    )
    db.add(quiz)
    await db.flush()

    created_questions: list[Question] = []
    for item in generated.questions[:num_questions]:
        valid_topic_id = item.topic_id if item.topic_id in topic_map else fallback_topic_id
        q = Question(
            quiz_id=quiz.id,
            topic_id=valid_topic_id,
            prompt=item.prompt.strip(),
            options=_normalize_options(item.options),
            correct_answer=_normalize_option_letter(item.correct_answer),
            explanation=item.explanation.strip(),
            source_page=item.source_page if item.source_page > 0 else sampled_chunks[0].page_number,
        )
        db.add(q)
        created_questions.append(q)

    await db.commit()
    await db.refresh(quiz)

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
            for q in created_questions
        ],
    )


async def submit_quiz_attempt(
    db: AsyncSession,
    *,
    user_id: int,
    payload: QuizAttemptRequest,
) -> QuizAttemptResponse:
    quiz_res = await db.execute(
        select(Quiz)
        .options(selectinload(Quiz.questions))
        .where(Quiz.id == payload.quiz_id, Quiz.user_id == user_id)
    )
    quiz = quiz_res.scalar_one_or_none()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")

    topic_res = await db.execute(select(Topic).where(Topic.document_id == quiz.document_id))
    topic_map = {t.id: t.name for t in topic_res.scalars().all()}

    submitted_map = {a.question_id: a.selected_answer.upper() for a in payload.answers}
    total_questions = len(quiz.questions)
    if total_questions == 0:
        raise HTTPException(status_code=400, detail="Quiz has no questions.")

    correct_count = 0
    topic_outcomes: dict[int, list[int]] = defaultdict(lambda: [0, 0])  # [total, correct]
    graded_out: list[GradedQuestionOut] = []

    attempt = QuizAttempt(
        user_id=user_id,
        quiz_id=quiz.id,
        score=0.0,
        total_questions=total_questions,
        correct_count=0,
    )
    db.add(attempt)
    await db.flush()

    for q in quiz.questions:
        selected = submitted_map.get(q.id, "")
        is_correct = selected == q.correct_answer.upper()
        if is_correct:
            correct_count += 1

        if q.topic_id is not None:
            topic_outcomes[q.topic_id][0] += 1
            if is_correct:
                topic_outcomes[q.topic_id][1] += 1

        db.add(
            Answer(
                attempt_id=attempt.id,
                question_id=q.id,
                topic_id=q.topic_id,
                selected_answer=selected or "-",
                is_correct=is_correct,
            )
        )
        graded_out.append(
            GradedQuestionOut(
                question_id=q.id,
                topic_id=q.topic_id,
                topic_name=topic_map.get(q.topic_id, "General") if q.topic_id else "General",
                selected_answer=selected or "-",
                correct_answer=q.correct_answer,
                is_correct=is_correct,
                explanation=q.explanation,
                source_page=q.source_page,
            )
        )

    attempt.correct_count = correct_count
    attempt.score = round((correct_count / total_questions) * 100.0, 1)

    updated_progress = await update_topic_progress(
        db,
        user_id=user_id,
        document_id=quiz.document_id,
        topic_outcomes={tid: (vals[0], vals[1]) for tid, vals in topic_outcomes.items()},
    )

    latest_plan_res = await db.execute(
        select(RevisionPlan)
        .where(
            RevisionPlan.user_id == user_id,
            RevisionPlan.document_id == quiz.document_id,
        )
        .order_by(RevisionPlan.created_at.desc())
        .limit(1)
    )
    latest_plan = latest_plan_res.scalar_one_or_none()
    if latest_plan is not None and latest_plan.exam_date >= date.today():
        # Keep the latest schedule aligned with mastery after every quiz.
        # The planner reads the user's current session and daily-time settings.
        await build_and_save_sprint_plan(
            db,
            user_id=user_id,
            document_id=quiz.document_id,
            exam_date=latest_plan.exam_date,
            daily_hours=None,
        )
    else:
        await db.commit()

    weak_topics = [
        WeakTopicOut(
            topic_id=p.topic_id,
            topic_name=topic_map.get(p.topic_id, "General"),
            accuracy=p.accuracy,
            total_attempts=p.total_attempts,
            is_weak=p.is_weak,
        )
        for p in updated_progress
        if p.is_weak
    ]
    weak_topics.sort(key=lambda item: item.accuracy)

    return QuizAttemptResponse(
        attempt_id=attempt.id,
        quiz_id=quiz.id,
        score=attempt.score,
        correct_count=correct_count,
        total_questions=total_questions,
        graded_questions=graded_out,
        weak_topics=weak_topics,
    )
