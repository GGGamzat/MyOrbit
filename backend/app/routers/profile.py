from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import get_today
from app.errors import AppError
from app.schemas import ProfileIn, ProfileOut
from app.services import profile as profile_service

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("", response_model=ProfileOut)
async def read_profile(session: AsyncSession = Depends(get_session), today: date = Depends(get_today)):
    profile = await profile_service.get_profile(session)
    if profile is None:
        raise AppError("profile_not_found", "Профиль ещё не создан", status_code=404)
    return profile_service.build_profile_out(profile, today)


@router.put("", response_model=ProfileOut)
async def save_profile(
    payload: ProfileIn,
    session: AsyncSession = Depends(get_session),
    today: date = Depends(get_today),
):
    profile_service.validate_birth_date(payload.birth_date, today)
    profile = await profile_service.upsert_profile(session, payload.birth_date, payload.interests)
    return profile_service.build_profile_out(profile, today)