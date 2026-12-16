from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.learning_progress import LearningProgress
from app.models.topic import Topic

TopicStatus = Literal["untested", "needs_review", "weak", "strong"]


def classify_topic_status(total_attempts: int, accuracy: float) -> TopicStatus:
    """Classify a topic only after the configured minimum evidence is available."""
    if total_attempts <= 0:
        return "untested"
    if total_attempts < settings.WEAKNESS_MIN_ATTEMPTS:
        return "needs_review"
    if accuracy < settings.WEAKNESS_ACCURACY_THRESHOLD:
        return "weak"
    return "strong"


def is_weak_accuracy(accuracy: float, total_attempts: int | None = None) -> bool:
    """Compatibility helper that applies the configured evidence threshold."""
    attempts = settings.WEAKNESS_MIN_ATTEMPTS if total_attempts is None else total_attempts
    return classify_topic_status(attempts, accuracy) == "weak"


async def update_topic_progress(
    db: AsyncSession,
    *,
    user_id: int,
    document_id: int,
    topic_outcomes: dict[int, tuple[int, int]],
) -> list[LearningProgress]:
    """
    Updates rolling accuracy per topic.
    `topic_outcomes` maps topic_id -> (attempts_added, correct_added).
    """
    if not topic_outcomes:
        return []

    topic_ids = sorted(topic_outcomes)
    # Serialize progress updates for the same topic, including the first insert,
    # so simultaneous submissions from different quizzes cannot lose increments.
    await db.execute(
        select(Topic.id)
        .where(Topic.id.in_(topic_ids))
        .order_by(Topic.id.asc())
        .with_for_update()
    )
    result = await db.execute(
        select(LearningProgress).where(
            LearningProgress.user_id == user_id,
            LearningProgress.topic_id.in_(topic_ids),
        )
    )
    existing_map = {row.topic_id: row for row in result.scalars().all()}

    updated_rows: list[LearningProgress] = []
    for topic_id, (added_total, added_correct) in topic_outcomes.items():
        if added_total <= 0:
            continue

        record = existing_map.get(topic_id)
        if record is None:
            record = LearningProgress(
                user_id=user_id,
                document_id=document_id,
                topic_id=topic_id,
                total_attempts=0,
                correct_attempts=0,
                accuracy=0.0,
                is_weak=False,
            )
            db.add(record)

        record.total_attempts += added_total
        record.correct_attempts += added_correct
        record.accuracy = round((record.correct_attempts / record.total_attempts) * 100.0, 1)
        record.is_weak = is_weak_accuracy(record.accuracy, record.total_attempts)
        updated_rows.append(record)

    await db.flush()
    return updated_rows
