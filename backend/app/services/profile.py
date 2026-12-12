from datetime import date

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import PROFILE_ID, Profile
from app.schemas import BirthdayOut, ProfileOut, ZodiacOut
from app.services.zodiac import birthday_info, calculate_age, zodiac_sign

MAX_AGE = 120


def validate_birth_date(birth_date: date, today: date) -> None:
    """Проверки, зависящие от «сегодня». Формат даты проверяет схема."""
    if birth_date > today:
        raise AppError(
            "birth_date_in_future", "Дата рождения не может быть в будущем", "birth_date", status_code=422
        )
    if calculate_age(birth_date, today) > MAX_AGE:
        raise AppError(
            "birth_date_too_old",
            f"Возраст не может превышать {MAX_AGE} лет",
            "birth_date",
            status_code=422,
        )


async def get_profile(session: AsyncSession) -> Profile | None:
    return await session.get(Profile, PROFILE_ID)


async def upsert_profile(session: AsyncSession, birth_date: date, interests: list[str]) -> Profile:
    """Атомарный INSERT ... ON CONFLICT: без гонок «проверил — вставил»."""
    stmt = (
        pg_insert(Profile)
        .values(id=PROFILE_ID, birth_date=birth_date, interests=interests)
        .on_conflict_do_update(
            index_elements=["id"],
            # onupdate модели на ON CONFLICT не срабатывает, поэтому updated_at ставим явно
            set_={"birth_date": birth_date, "interests": interests, "updated_at": func.now()},
        )
    )
    await session.execute(stmt)
    await session.commit()
    profile = await session.get(Profile, PROFILE_ID)
    assert profile is not None
    return profile


def build_profile_out(profile: Profile, today: date) -> ProfileOut:
    sign = zodiac_sign(profile.birth_date)
    bday = birthday_info(profile.birth_date, today)
    return ProfileOut(
        birth_date=profile.birth_date,
        interests=list(profile.interests),
        age=calculate_age(profile.birth_date, today),
        zodiac=ZodiacOut(
            id=sign.id,
            name=sign.name,
            symbol=sign.symbol,
            start=f"{sign.start[0]:02d}-{sign.start[1]:02d}",
            end=f"{sign.end[0]:02d}-{sign.end[1]:02d}",
            date_range=sign.date_range,
        ),
        birthday=BirthdayOut(
            next_date=bday.next_date,
            days_until=bday.days_until,
            is_today=bday.is_today,
            is_tomorrow=bday.is_tomorrow,
        ),
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )