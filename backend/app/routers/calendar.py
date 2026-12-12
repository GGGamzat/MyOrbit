from datetime import date

from fastapi import APIRouter, Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import get_today
from app.schemas import CalendarOut
from app.services import calendar_view

router = APIRouter(prefix="/api/calendar", tags=["calendar"])


@router.get("/{year}/{month}", response_model=CalendarOut)
async def read_month(
    year: int = Path(ge=1900, le=2100),
    month: int = Path(ge=1, le=12),
    session: AsyncSession = Depends(get_session),
    today: date = Depends(get_today),
):
    return await calendar_view.get_month(session, year, month, today)