from collections import defaultdict
from datetime import date
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.learning.revision_planner import build_and_save_sprint_plan
from app.learning.weakness_engine import is_weak_accuracy
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.learning_progress import LearningProgress, RevisionPlan, RevisionPlanItem
from app.models.topic import Topic
from app.schemas.learning import (
    SprintDayOut,
    SprintItemOut,
    SprintPlanResponse,
    ToggleItemResponse,
)


async def _serialize_plan(db: AsyncSession, plan: RevisionPlan, user_id: int) -> SprintPlanResponse:
    doc_res = await db.execute(
        select(Document).where(Document.id == plan.document_id, Document.user_id == user_id)
    )
    doc = doc_res.scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Sprint plan not found.")

    topics_res = await db.execute(select(Topic).where(Topic.document_id == plan.document_id))
    topic_map = {t.id: t.name for t in topics_res.scalars().all()}

    prog_res = await db.execute(
        select(LearningProgress).where(
            LearningProgress.user_id == user_id,
            LearningProgress.document_id == plan.document_id,
        )
    )
    prog_map = {p.topic_id: p for p in prog_res.scalars().all()}

    items_res = await db.execute(
        select(RevisionPlanItem)
        .where(RevisionPlanItem.plan_id == plan.id)
        .order_by(RevisionPlanItem.day_number.asc(), RevisionPlanItem.id.asc())
    )
    items = list(items_res.scalars().all())

    all_chunk_ids = {cid for item in items for cid in (item.focus_chunk_ids or [])}
    chunk_page_map: dict[int, int] = {}
    if all_chunk_ids:
        chunk_rows = (
            await db.execute(select(Chunk.id, Chunk.page_number).where(Chunk.id.in_(all_chunk_ids)))
        ).all()
        chunk_page_map = {cid: page for cid, page in chunk_rows}

    days_dict: dict[int, list[SprintItemOut]] = defaultdict(list)
    day_dates: dict[int, date] = {}

    for item in items:
        prog = prog_map.get(item.topic_id)
        pages = sorted({chunk_page_map[cid] for cid in (item.focus_chunk_ids or []) if cid in chunk_page_map})
        day_dates[item.day_number] = item.scheduled_date
        days_dict[item.day_number].append(
            SprintItemOut(
                id=item.id,
                topic_id=item.topic_id,
                topic_name=topic_map.get(item.topic_id, "General"),
                accuracy=prog.accuracy if prog and prog.total_attempts > 0 else None,
                is_weak=(is_weak_accuracy(prog.accuracy, prog.total_attempts) if prog else False),
                day_number=item.day_number,
                scheduled_date=item.scheduled_date,
                duration_minutes=item.duration_minutes,
                priority=item.priority,
                focus_chunk_ids=item.focus_chunk_ids or [],
                focus_pages=pages,
                completed=item.completed,
            )
        )

    days_out = [
        SprintDayOut(
            day_number=day_num,
            scheduled_date=day_dates[day_num],
            total_minutes=sum(i.duration_minutes for i in day_items),
            items=day_items,
        )
        for day_num, day_items in sorted(days_dict.items())
    ]

    return SprintPlanResponse(
        plan_id=plan.id,
        document_id=plan.document_id,
        document_title=doc.title,
        exam_date=plan.exam_date,
        daily_hours=plan.daily_hours,
        days_remaining=len(days_out),
        days=days_out,
    )


async def create_sprint_plan(
    db: AsyncSession,
    *,
    user_id: int,
    document_id: int,
    exam_date: date,
    daily_hours: float | None,
) -> SprintPlanResponse:
    plan = await build_and_save_sprint_plan(
        db,
        user_id=user_id,
        document_id=document_id,
        exam_date=exam_date,
        daily_hours=daily_hours,
    )
    return await _serialize_plan(db, plan, user_id)


async def get_latest_sprint_plan(
    db: AsyncSession,
    *,
    user_id: int,
    document_id: int,
) -> SprintPlanResponse | None:
    document_res = await db.execute(
        select(Document.id).where(Document.id == document_id, Document.user_id == user_id)
    )
    if document_res.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    res = await db.execute(
        select(RevisionPlan)
        .where(RevisionPlan.user_id == user_id, RevisionPlan.document_id == document_id)
        .order_by(RevisionPlan.created_at.desc())
        .limit(1)
    )
    plan = res.scalar_one_or_none()
    if not plan:
        return None
    return await _serialize_plan(db, plan, user_id)


async def toggle_sprint_item(
    db: AsyncSession,
    *,
    user_id: int,
    item_id: int,
) -> ToggleItemResponse:
    res = await db.execute(
        select(RevisionPlanItem)
        .options(selectinload(RevisionPlanItem.plan))
        .where(RevisionPlanItem.id == item_id)
    )
    item = res.scalar_one_or_none()
    if not item or item.plan.user_id != user_id:
        raise HTTPException(status_code=404, detail="Sprint item not found.")

    item.completed = not item.completed
    await db.commit()
    return ToggleItemResponse(item_id=item.id, completed=item.completed)
