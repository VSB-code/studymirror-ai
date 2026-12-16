from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.learning.weakness_engine import classify_topic_status
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.learning_progress import LearningProgress, RevisionPlan, RevisionPlanItem
from app.models.topic import Topic
from app.models.user import User

UNSEEN_EFFECTIVE_ACCURACY = 55.0
MAX_SPRINT_DAYS = 14


def allocate_sprint_slot_days(total_slots: int, slots_per_day: int) -> list[int]:
    """Return the 1-based study day assigned to each sequential revision slot."""
    if total_slots <= 0 or slots_per_day <= 0:
        return []
    return [(slot_index // slots_per_day) + 1 for slot_index in range(total_slots)]


@dataclass
class _TopicCandidate:
    topic_id: int
    effective_score: float
    is_weak: bool
    priority: str
    focus_chunk_ids: list[int]


async def build_and_save_sprint_plan(
    db: AsyncSession,
    *,
    user_id: int,
    document_id: int,
    exam_date: date,
    daily_hours: float | None,
) -> RevisionPlan:
    doc_res = await db.execute(
        select(Document).where(Document.id == document_id, Document.user_id == user_id)
    )
    doc = doc_res.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    if doc.status != "ready":
        raise HTTPException(status_code=400, detail="Document must be ready before planning a sprint.")

    user_res = await db.execute(select(User).where(User.id == user_id))
    user = user_res.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")

    effective_daily_hours = (
        user.default_daily_hours if daily_hours is None else daily_hours
    )
    if not 0.5 <= effective_daily_hours <= 12:
        raise HTTPException(status_code=400, detail="Daily study time must be between 0.5 and 12 hours.")
    slot_minutes = user.preferred_session_minutes

    today = date.today()
    if exam_date < today:
        raise HTTPException(status_code=400, detail="Exam date must be today or in the future.")
    days_remaining = max(1, min((exam_date - today).days, MAX_SPRINT_DAYS))
    slots_per_day = max(1, int((effective_daily_hours * 60) // slot_minutes))
    total_slots = days_remaining * slots_per_day

    topics_res = await db.execute(
        select(Topic).where(Topic.document_id == doc.id).order_by(Topic.id.asc())
    )
    topics = list(topics_res.scalars().all())
    if not topics:
        raise HTTPException(status_code=400, detail="No topics found for this document.")

    progress_res = await db.execute(
        select(LearningProgress).where(
            LearningProgress.user_id == user_id,
            LearningProgress.document_id == doc.id,
        )
    )
    progress_map = {p.topic_id: p for p in progress_res.scalars().all()}

    chunks_res = await db.execute(
        select(Chunk.id, Chunk.topic_id)
        .where(Chunk.document_id == doc.id)
        .order_by(Chunk.chunk_index.asc())
    )
    chunks_by_topic: dict[int, list[int]] = defaultdict(list)
    for chunk_id, topic_id in chunks_res.all():
        if topic_id is not None and len(chunks_by_topic[topic_id]) < 4:
            chunks_by_topic[topic_id].append(chunk_id)

    candidates: list[_TopicCandidate] = []
    for topic in topics:
        prog = progress_map.get(topic.id)
        status = classify_topic_status(
            prog.total_attempts if prog is not None else 0,
            prog.accuracy if prog is not None else 0.0,
        )
        if status == "untested":
            effective = UNSEEN_EFFECTIVE_ACCURACY
            is_weak = False
            priority = "medium"
        elif status == "weak":
            effective = prog.accuracy
            is_weak = True
            priority = "high"
        else:
            effective = prog.accuracy
            is_weak = False
            priority = "medium" if status == "needs_review" else "low"

        candidates.append(
            _TopicCandidate(
                topic_id=topic.id,
                effective_score=effective,
                is_weak=is_weak,
                priority=priority,
                focus_chunk_ids=chunks_by_topic.get(topic.id, []),
            )
        )

    # Weak topics lead; insufficient evidence is scheduled before strong topics.
    candidates.sort(key=lambda c: (0 if c.is_weak else 1, c.effective_score, c.topic_id))

    # Build ordered slot queue: weak topics get an extra reinforcement pass before strong topics
    queue: list[_TopicCandidate] = []
    weak_candidates = [c for c in candidates if c.is_weak]
    other_candidates = [c for c in candidates if not c.is_weak]

    # Pass 1: every weak topic immediately on Day 1
    queue.extend(weak_candidates)
    # Pass 2: unseen and strong topics for syllabus coverage
    queue.extend(other_candidates)
    # Pass 3+: spaced repetition reinforcement favoring weak topics until total_slots filled
    reinforcement_pool = weak_candidates if weak_candidates else candidates
    idx = 0
    while len(queue) < total_slots:
        queue.append(reinforcement_pool[idx % len(reinforcement_pool)])
        idx += 1

    scheduled_slots = queue[:total_slots]

    plan = RevisionPlan(
        user_id=user_id,
        document_id=doc.id,
        exam_date=exam_date,
        daily_hours=effective_daily_hours,
    )
    db.add(plan)
    await db.flush()

    allocated_days = allocate_sprint_slot_days(len(scheduled_slots), slots_per_day)
    for candidate, day_number in zip(scheduled_slots, allocated_days):
        scheduled_date = today + timedelta(days=day_number - 1)
        db.add(
            RevisionPlanItem(
                plan_id=plan.id,
                topic_id=candidate.topic_id,
                day_number=day_number,
                scheduled_date=scheduled_date,
                duration_minutes=slot_minutes,
                priority=candidate.priority,
                focus_chunk_ids=candidate.focus_chunk_ids,
                completed=False,
            )
        )

    await db.commit()
    await db.refresh(plan)
    return plan
