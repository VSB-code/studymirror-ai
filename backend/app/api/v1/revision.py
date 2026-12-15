from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.learning import SprintPlanRequest, SprintPlanResponse, ToggleItemResponse
from app.services.revision_service import (
    create_sprint_plan,
    get_latest_sprint_plan,
    toggle_sprint_item,
)

router = APIRouter(prefix="/revision", tags=["revision"])


@router.post("/sprint", response_model=SprintPlanResponse)
async def generate_sprint(
    payload: SprintPlanRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await create_sprint_plan(
        db,
        user_id=current_user.id,
        document_id=payload.document_id,
        exam_date=payload.exam_date,
        daily_hours=payload.daily_hours,
    )


@router.get("/sprint/{doc_id}", response_model=SprintPlanResponse)
async def fetch_latest_sprint(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    plan = await get_latest_sprint_plan(db, user_id=current_user.id, document_id=doc_id)
    if not plan:
        raise HTTPException(status_code=404, detail="No sprint plan generated for this document yet.")
    return plan


@router.patch("/items/{item_id}/toggle", response_model=ToggleItemResponse)
async def toggle_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await toggle_sprint_item(db, user_id=current_user.id, item_id=item_id)
