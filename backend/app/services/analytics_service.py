from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.learning.weakness_engine import classify_topic_status
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.learning_progress import LearningProgress
from app.models.topic import Topic
from app.models.quiz import QuizAttempt
from app.schemas.learning import (
    TopicProgressOut,
    WeeklyActivityDay,
    WeeklyActivityResponse,
    WeaknessAnalyticsResponse,
)


def calculate_tested_topic_mastery(accuracies: list[float]) -> float | None:
    """Average accuracy across topics with at least one recorded question answer."""
    if not accuracies:
        return None
    return round(sum(accuracies) / len(accuracies), 1)


def calculate_topic_coverage(tested_topics: int, total_topics: int) -> float:
    """Return the share of available topics with at least one recorded answer."""
    if total_topics <= 0:
        return 0.0
    return round((tested_topics / total_topics) * 100.0, 1)


def calculate_average_quiz_score(scores: list[float]) -> float | None:
    """Average recorded quiz percentages, or None when the period has no attempts."""
    if not scores:
        return None
    return round(sum(scores) / len(scores), 1)


async def get_weakness_analytics(
    db: AsyncSession,
    *,
    user_id: int,
    document_id: int | None = None,
) -> WeaknessAnalyticsResponse:
    stmt = (
        select(Topic, Document.title, LearningProgress)
        .join(Document, Topic.document_id == Document.id)
        .outerjoin(
            LearningProgress,
            (LearningProgress.topic_id == Topic.id) & (LearningProgress.user_id == user_id),
        )
        .where(Document.user_id == user_id, Document.status == "ready")
    )
    if document_id is not None:
        stmt = stmt.where(Document.id == document_id)

    rows = (await db.execute(stmt)).all()
    topic_ids = [topic.id for topic, _, _ in rows]
    pages_by_topic: dict[int, list[int]] = {}
    if topic_ids:
        page_rows = (
            await db.execute(
                select(Chunk.topic_id, Chunk.page_number)
                .where(Chunk.topic_id.in_(topic_ids))
                .order_by(Chunk.topic_id.asc(), Chunk.page_number.asc())
            )
        ).all()
        for topic_id, page_number in page_rows:
            pages = pages_by_topic.setdefault(topic_id, [])
            if page_number not in pages and len(pages) < 4:
                pages.append(page_number)

    topics_out: list[TopicProgressOut] = []
    tested_accuracies: list[float] = []
    weak_count = 0
    strong_count = 0
    untested_count = 0
    needs_review_count = 0

    for topic, doc_title, progress in rows:
        if progress is None or progress.total_attempts == 0:
            status = classify_topic_status(0, 0.0)
            untested_count += 1
            topics_out.append(
                TopicProgressOut(
                    topic_id=topic.id,
                    topic_name=topic.name,
                    document_id=topic.document_id,
                    document_title=doc_title,
                    source_pages=pages_by_topic.get(topic.id, []),
                    total_attempts=0,
                    correct_attempts=0,
                    accuracy=0.0,
                    is_weak=False,
                    status=status,
                )
            )
        else:
            tested_accuracies.append(progress.accuracy)
            status = classify_topic_status(progress.total_attempts, progress.accuracy)
            if status == "weak":
                weak_count += 1
            elif status == "needs_review":
                needs_review_count += 1
            elif status == "strong":
                strong_count += 1
            topics_out.append(
                TopicProgressOut(
                    topic_id=topic.id,
                    topic_name=topic.name,
                    document_id=topic.document_id,
                    document_title=doc_title,
                    source_pages=pages_by_topic.get(topic.id, []),
                    total_attempts=progress.total_attempts,
                    correct_attempts=progress.correct_attempts,
                    accuracy=progress.accuracy,
                    is_weak=status == "weak",
                    status=status,
                )
            )

    # Weak and low-evidence topics come before untested and well-tested topics.
    order_rank = {"weak": 0, "needs_review": 1, "untested": 2, "strong": 3}
    topics_out.sort(key=lambda t: (order_rank[t.status], t.accuracy, t.topic_name.lower()))

    tested_topic_mastery = calculate_tested_topic_mastery(tested_accuracies)
    topic_coverage = calculate_topic_coverage(len(tested_accuracies), len(topics_out))

    return WeaknessAnalyticsResponse(
        total_topics=len(topics_out),
        weak_count=weak_count,
        strong_count=strong_count,
        untested_count=untested_count,
        needs_review_count=needs_review_count,
        weakness_threshold=settings.WEAKNESS_ACCURACY_THRESHOLD,
        minimum_attempts=settings.WEAKNESS_MIN_ATTEMPTS,
        average_accuracy=tested_topic_mastery,
        tested_topic_mastery=tested_topic_mastery,
        topic_coverage=topic_coverage,
        tested_topic_count=len(tested_accuracies),
        exam_readiness=tested_topic_mastery,
        topics=topics_out,
    )


async def get_weekly_quiz_activity(
    db: AsyncSession,
    *,
    user_id: int,
) -> WeeklyActivityResponse:
    """Return real quiz attempts for the current and previous six UTC dates."""
    today = datetime.now(timezone.utc).date()
    first_day = today - timedelta(days=6)
    start_at = datetime.combine(first_day, time.min, tzinfo=timezone.utc)
    end_at = datetime.combine(today + timedelta(days=1), time.min, tzinfo=timezone.utc)
    rows = (
        await db.execute(
            select(QuizAttempt.created_at, QuizAttempt.score).where(
                QuizAttempt.user_id == user_id,
                QuizAttempt.created_at >= start_at,
                QuizAttempt.created_at < end_at,
            )
        )
    ).all()

    aggregates: dict[date, list[float]] = {first_day + timedelta(days=i): [] for i in range(7)}
    for created_at, score in rows:
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        day = created_at.astimezone(timezone.utc).date()
        if day in aggregates:
            aggregates[day].append(float(score))

    all_scores = [float(score) for _, score in rows]
    return WeeklyActivityResponse(
        total_attempts=len(all_scores),
        average_quiz_score=calculate_average_quiz_score(all_scores),
        days=[
            WeeklyActivityDay(
                day=day,
                quiz_attempts=len(scores),
                average_quiz_score=calculate_average_quiz_score(scores),
            )
            for day, scores in aggregates.items()
        ]
    )
