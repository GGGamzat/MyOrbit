from datetime import date, datetime, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import Habit, HabitCheck
from app.schemas import (
    CompletionOut,
    DayHabitOut,
    DayOut,
    HabitCreate,
    HabitOut,
    HabitPatch,
    HabitStatsOut,
    HistoryOut,
)
from app.services.habit_stats import HabitStats, compute_stats

MAX_ACTIVE_HABITS = 20
MAX_HISTORY_DAYS = 366


def title_key(title: str) -> str:
    return title.casefold()


# ---------- Поиск и загрузка ----------


async def get_habit(session: AsyncSession, habit_id: int, *, include_archived: bool = False) -> Habit:
    habit = await session.get(Habit, habit_id)
    if habit is None or (habit.archived_at is not None and not include_archived):
        raise AppError("habit_not_found", "Привычка не найдена", status_code=404)
    return habit


async def list_active(session: AsyncSession) -> list[Habit]:
    result = await session.scalars(select(Habit).where(Habit.archived_at.is_(None)).order_by(Habit.id))
    return list(result)


async def load_check_dates(session: AsyncSession, habit_ids: list[int]) -> dict[int, set[date]]:
    """Все отметки привычек одним запросом: не больше 20 активных привычек, поэтому объём небольшой."""
    result: dict[int, set[date]] = {hid: set() for hid in habit_ids}
    if not habit_ids:
        return result
    rows = await session.execute(
        select(HabitCheck.habit_id, HabitCheck.date).where(HabitCheck.habit_id.in_(habit_ids))
    )
    for habit_id, day in rows:
        result[habit_id].add(day)
    return result


# ---------- Преобразование в ответы ----------


def _stats_out(stats: HabitStats) -> HabitStatsOut:
    return HabitStatsOut(
        current_streak=stats.current_streak,
        best_streak=stats.best_streak,
        completion_30d=CompletionOut(
            done=stats.completion.done, total=stats.completion.total, percent=stats.completion.percent
        ),
    )


def build_habit_out(habit: Habit, done_dates: set[date], today: date) -> HabitOut:
    return HabitOut(
        id=habit.id,
        title=habit.title,
        emoji=habit.emoji,
        color=habit.color,
        start_date=habit.start_date,
        created_at=habit.created_at,
        stats=_stats_out(compute_stats(done_dates, habit.start_date, today)),
    )


async def habit_out(session: AsyncSession, habit: Habit, today: date) -> HabitOut:
    dates = await load_check_dates(session, [habit.id])
    return build_habit_out(habit, dates[habit.id], today)


# ---------- CRUD ----------


async def _ensure_title_free(session: AsyncSession, title: str, exclude_id: int | None = None) -> None:
    stmt = select(Habit.id).where(Habit.archived_at.is_(None), Habit.title_key == title_key(title))
    if exclude_id is not None:
        stmt = stmt.where(Habit.id != exclude_id)
    if await session.scalar(stmt.limit(1)) is not None:
        raise AppError(
            "duplicate_habit_title", "Привычка с таким названием уже есть", "title", status_code=409
        )


async def _commit_unique(session: AsyncSession) -> None:
    """Предварительная проверка выше нужна для понятной ошибки, а уникальный индекс защищает от гонки."""
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise AppError(
            "duplicate_habit_title", "Привычка с таким названием уже есть", "title", status_code=409
        ) from None


async def create_habit(session: AsyncSession, data: HabitCreate, today: date) -> Habit:
    active = await session.scalar(
        select(func.count()).select_from(Habit).where(Habit.archived_at.is_(None))
    )
    if (active or 0) >= MAX_ACTIVE_HABITS:
        raise AppError(
            "habit_limit_reached",
            f"Можно держать не больше {MAX_ACTIVE_HABITS} активных привычек",
            status_code=409,
        )
    await _ensure_title_free(session, data.title)
    habit = Habit(
        title=data.title,
        title_key=title_key(data.title),
        emoji=data.emoji,
        color=data.color,
        start_date=today,
    )
    session.add(habit)
    await _commit_unique(session)
    await session.refresh(habit)  # подтягиваем created_at (server_default)
    return habit


async def update_habit(session: AsyncSession, habit: Habit, patch: HabitPatch) -> Habit:
    fields = patch.model_fields_set
    if not fields:
        raise AppError("empty_patch", "В запросе нет полей для изменения", status_code=422)
    if "title" in fields and patch.title is not None:
        await _ensure_title_free(session, patch.title, exclude_id=habit.id)
        habit.title = patch.title
        habit.title_key = title_key(patch.title)
    if "emoji" in fields:
        habit.emoji = patch.emoji
    if "color" in fields:
        habit.color = patch.color
    await _commit_unique(session)
    return habit


async def archive_habit(session: AsyncSession, habit: Habit) -> None:
    """Мягкое удаление: строки habit_checks остаются, история сохраняется."""
    habit.archived_at = datetime.now(timezone.utc)
    await session.commit()


# ---------- Отметки ----------


def validate_check_date(day: date, start_date: date, today: date) -> None:
    if day > today:
        raise AppError("check_date_in_future", "Нельзя отмечать будущие дни", "date", status_code=422)
    if day < start_date:
        raise AppError(
            "check_date_before_start",
            f"Нельзя отмечать дни раньше создания привычки ({start_date.isoformat()})",
            "date",
            status_code=422,
        )


async def set_check(session: AsyncSession, habit: Habit, day: date, done: bool, today: date) -> bool:
    """Идемпотентно: повтор того же состояния ничего не меняет и не падает."""
    validate_check_date(day, habit.start_date, today)
    if done:
        stmt = (
            pg_insert(HabitCheck)
            .values(habit_id=habit.id, date=day)
            .on_conflict_do_nothing(index_elements=["habit_id", "date"])
        )
    else:
        stmt = delete(HabitCheck).where(HabitCheck.habit_id == habit.id, HabitCheck.date == day)
    await session.execute(stmt)
    await session.commit()
    return done


# ---------- Представления ----------


async def build_day(session: AsyncSession, day: date, today: date) -> DayOut:
    # В день раньше создания привычки её просто не было, поэтому в этот день она не показывается
    habits = [h for h in await list_active(session) if h.start_date <= day]
    done_ids: set[int] = set()
    if habits:
        rows = await session.scalars(
            select(HabitCheck.habit_id).where(
                HabitCheck.date == day, HabitCheck.habit_id.in_([h.id for h in habits])
            )
        )
        done_ids = set(rows)
    can_check = day <= today
    return DayOut(
        date=day,
        is_today=day == today,
        is_future=day > today,
        habits=[
            DayHabitOut(
                id=h.id,
                title=h.title,
                emoji=h.emoji,
                color=h.color,
                done=h.id in done_ids,
                can_check=can_check,
            )
            for h in habits
        ],
    )


def validate_history_range(start: date, end: date) -> None:
    if start > end:
        raise AppError("invalid_range", "Начало периода позже конца", "from", status_code=422)
    if (end - start).days + 1 > MAX_HISTORY_DAYS:
        raise AppError(
            "range_too_large", f"Период не должен превышать {MAX_HISTORY_DAYS} дней", "to", status_code=422
        )


async def build_history(
    session: AsyncSession, habit: Habit, start: date, end: date, today: date
) -> HistoryOut:
    rows = await session.scalars(
        select(HabitCheck.date)
        .where(HabitCheck.habit_id == habit.id, HabitCheck.date.between(start, end))
        .order_by(HabitCheck.date)
    )
    all_dates = (await load_check_dates(session, [habit.id]))[habit.id]
    return HistoryOut(
        habit_id=habit.id,
        title=habit.title,
        archived=habit.archived_at is not None,
        from_date=start,
        to_date=end,
        checks=list(rows),
        stats=_stats_out(compute_stats(all_dates, habit.start_date, today)),
    )