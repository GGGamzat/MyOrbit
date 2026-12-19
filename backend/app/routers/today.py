from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.config import settings
from app.deps import get_today

router = APIRouter(prefix="/api", tags=["today"])


class TodayOut(BaseModel):
    today: date
    timezone: str


@router.get("/today", response_model=TodayOut)
async def read_today(today: date = Depends(get_today)):
    """«Сегодня» по часам сервера: фронтенд берёт день отсюда, а не из часов браузера,
    чтобы разрешённые на клиенте отметки совпадали с проверкой на сервере (check_date_in_future)."""
    return TodayOut(today=today, timezone=settings.timezone)