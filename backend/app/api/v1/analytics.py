from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.learning import WeeklyActivityResponse, WeaknessAnalyticsResponse
from app.services.analytics_service import get_weekly_quiz_activity, get_weakness_analytics

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/activity/weekly", response_model=WeeklyActivityResponse)
async def weekly_activity(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await get_weekly_quiz_activity(db, user_id=current_user.id)


@router.get("/weaknesses", response_model=WeaknessAnalyticsResponse)
async def weakness_analytics(
    document_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await get_weakness_analytics(
        db,
        user_id=current_user.id,
        document_id=document_id,
    )
