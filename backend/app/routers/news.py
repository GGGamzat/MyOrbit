from datetime import datetime

import httpx
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import get_http_client, get_now
from app.errors import AppError
from app.interests import INTEREST_IDS
from app.models import Profile
from app.news_sources import DEFAULT_NEWS_LIMIT, MAX_NEWS_LIMIT
from app.schemas import NewsOut, RankingInfoOut
from app.services import news as svc
from app.services import profile as profile_service

router = APIRouter(prefix="/api/news", tags=["news"])


def news_params(
    limit: int = Query(DEFAULT_NEWS_LIMIT, ge=1, le=MAX_NEWS_LIMIT),
    category: str | None = Query(None),
) -> tuple[int, str | None]:
    if category is not None and category not in INTEREST_IDS:
        raise AppError("unknown_category", f"Неизвестная категория: {category}", "category", status_code=422)
    return limit, category


async def _require_profile(session: AsyncSession) -> Profile:
    profile = await profile_service.get_profile(session)
    if profile is None:
        raise AppError("profile_not_found", "Профиль ещё не создан", status_code=404)
    return profile


@router.get("", response_model=NewsOut)
async def read_news(
    params: tuple[int, str | None] = Depends(news_params),
    session: AsyncSession = Depends(get_session),
    client: httpx.AsyncClient = Depends(get_http_client),
    now: datetime = Depends(get_now),
):
    limit, category = params
    profile = await _require_profile(session)  # без профиля в сеть не ходим
    return await svc.get_news(session, client, profile, now, limit, category, force=False)


@router.post("/refresh", response_model=NewsOut)
async def refresh_news(
    params: tuple[int, str | None] = Depends(news_params),
    session: AsyncSession = Depends(get_session),
    client: httpx.AsyncClient = Depends(get_http_client),
    now: datetime = Depends(get_now),
):
    limit, category = params
    profile = await _require_profile(session)
    return await svc.get_news(session, client, profile, now, limit, category, force=True)


@router.get("/ranking", response_model=RankingInfoOut)
async def read_ranking():
    return svc.build_ranking_info()