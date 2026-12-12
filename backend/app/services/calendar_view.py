import calendar
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Habit, HabitCheck
from app.schemas import CalendarDayOut, CalendarOut
from app.services import habits as habits_service
from app.services.habit_stats import percent_of
from app.services.profile import get_profile
from app.services.zodiac import birthday_in_year


def build_calendar_days(
    year: int,
    month: int,
    today: date,
    habit_starts: list[date],
    done_by_date: dict[date, int],
    birthday: date | None,
) -> list[CalendarDayOut]:
    """Чистая функция: вся логика месяца без обращения к БД.

    Знаменатель дня: активные привычки, у которых start_date <= этого дня.
    Для будущих дней done = 0 и percent = null.
    """
    days_in_month = calendar.monthrange(year, month)[1]
    result: list[CalendarDayOut] = []
    for n in range(1, days_in_month + 1):
        d = date(year, month, n)
        total = sum(1 for start in habit_starts if start <= d)
        is_future = d > today
        done = 0 if is_future else done_by_date.get(d, 0)
        result.append(
            CalendarDayOut(
                date=d,
                day=n,
                is_today=d == today,
                is_future=is_future,
                is_birthday=birthday == d,
                habits_total=total,
                habits_done=done,
                percent=None if is_future or total == 0 else percent_of(done, total),
            )
        )
    return result


async def get_month(session: AsyncSession, year: int, month: int, today: date) -> CalendarOut:
    first = date(year, month, 1)
    last = date(year, month, calendar.monthrange(year, month)[1])

    habits = await habits_service.list_active(session)
    # Один агрегирующий запрос на месяц; архивные привычки в календаре не считаются
    rows = await session.execute(
        select(HabitCheck.date, func.count())
        .join(Habit, Habit.id == HabitCheck.habit_id)
        .where(Habit.archived_at.is_(None), HabitCheck.date.between(first, last))
        .group_by(HabitCheck.date)
    )
    done_by_date = {day: count for day, count in rows}

    birthday: date | None = None
    profile = await get_profile(session)
    if profile is not None:
        candidate = birthday_in_year(profile.birth_date, year)  # 29 февраля → 1 марта в невисокосный год
        if candidate.month == month:
            birthday = candidate

    return CalendarOut(
        year=year,
        month=month,
        birthday=birthday,
        days=build_calendar_days(year, month, today, [h.start_date for h in habits], done_by_date, birthday),
    )