from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dates import parse_iso_date
from app.db import get_session
from app.deps import get_today
from app.errors import AppError
from app.schemas import HoroscopeOut
from app.services import horoscope as svc
from app.services import profile as profile_service
from app.services.zodiac import zodiac_sign

router = APIRouter(prefix="/api/horoscope", tags=["entertainment"])


@router.get("/{day}", response_model=HoroscopeOut)
async def read_horoscope(
    day: str,
    session: AsyncSession = Depends(get_session),
    today: date = Depends(get_today),
):
    parsed = parse_iso_date(day, "date")
    svc.validate_horoscope_date(parsed, today)
    profile = await profile_service.get_profile(session)
    if profile is None:
        raise AppError("profile_not_found", "Профиль ещё не создан", status_code=404)
    return svc.build_horoscope_out(zodiac_sign(profile.birth_date), parsed)