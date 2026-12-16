from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import get_now
from app.schemas import AdaptationOut, AdaptationResetOut, FeedbackIn, FeedbackOut
from app.services import adaptation as svc

router = APIRouter(prefix="/api/news", tags=["news-adaptation"])

# id новости = url_hash = sha256 в нижнем регистре, ровно 64 hex-символа. Иное: 422 validation_error, field=news_id
NewsId = Annotated[str, Path(pattern=r"^[0-9a-f]{64}$", description="id новости (64 hex-символа)")]


@router.put("/{news_id}/feedback", response_model=FeedbackOut)
async def put_feedback(
    news_id: NewsId,
    payload: FeedbackIn,
    session: AsyncSession = Depends(get_session),
    now: datetime = Depends(get_now),
):
    """Поставить или заменить отметку. Повтор того же значения ничего не меняет."""
    row = await svc.set_feedback(session, news_id, payload.value, now)
    return svc.feedback_out(row)


@router.delete("/{news_id}/feedback", status_code=204)
async def delete_feedback(
    news_id: NewsId,
    session: AsyncSession = Depends(get_session),
    now: datetime = Depends(get_now),
):
    """Снять отметку. Идемпотентно: 204 и когда отметки не было."""
    await svc.remove_feedback(session, news_id, now)
    return Response(status_code=204)


@router.get("/adaptation", response_model=AdaptationOut)
async def read_adaptation(session: AsyncSession = Depends(get_session), now: datetime = Depends(get_now)):
    return await svc.build_adaptation_out(session, now)


@router.delete("/adaptation", response_model=AdaptationResetOut)
async def reset_adaptation(session: AsyncSession = Depends(get_session), now: datetime = Depends(get_now)):
    """Полный сброс адаптации: веса, счётчики и история отметок. Идемпотентно."""
    return await svc.reset_adaptation(session, now)