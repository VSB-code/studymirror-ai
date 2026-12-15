from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.learning_progress import LearningProgress
from app.models.topic import Topic
from app.schemas.learning import TopicProgressOut, WeaknessAnalyticsResponse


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

    topics_out: list[TopicProgressOut] = []
    tested_accuracies: list[float] = []
    weak_count = 0
    strong_count = 0
    untested_count = 0

    for topic, doc_title, progress in rows:
        if progress is None or progress.total_attempts == 0:
            status = "untested"
            untested_count += 1
            topics_out.append(
                TopicProgressOut(
                    topic_id=topic.id,
                    topic_name=topic.name,
                    document_id=topic.document_id,
                    document_title=doc_title,
                    total_attempts=0,
                    correct_attempts=0,
                    accuracy=0.0,
                    is_weak=False,
                    status=status,
                )
            )
        else:
            tested_accuracies.append(progress.accuracy)
            if progress.is_weak:
                status = "weak"
                weak_count += 1
            else:
                status = "strong"
                strong_count += 1
            topics_out.append(
                TopicProgressOut(
                    topic_id=topic.id,
                    topic_name=topic.name,
                    document_id=topic.document_id,
                    document_title=doc_title,
                    total_attempts=progress.total_attempts,
                    correct_attempts=progress.correct_attempts,
                    accuracy=progress.accuracy,
                    is_weak=progress.is_weak,
                    status=status,
                )
            )

    # Weakest tested topics first, then untested, then strong topics
    order_rank = {"weak": 0, "untested": 1, "strong": 2}
    topics_out.sort(key=lambda t: (order_rank[t.status], t.accuracy, t.topic_name.lower()))

    avg_accuracy = (
        round(sum(tested_accuracies) / len(tested_accuracies), 1)
        if tested_accuracies
        else 0.0
    )
    exam_readiness = (
        round(sum(tested_accuracies) / len(topics_out), 1)
        if topics_out
        else 0.0
    )

    return WeaknessAnalyticsResponse(
        total_topics=len(topics_out),
        weak_count=weak_count,
        strong_count=strong_count,
        untested_count=untested_count,
        average_accuracy=avg_accuracy,
        exam_readiness=exam_readiness,
        topics=topics_out,
    )
