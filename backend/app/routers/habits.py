from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.dates import parse_iso_date
from app.db import get_session
from app.deps import get_today
from app.schemas import (
    CheckIn,
    CheckOut,
    DayOut,
    HabitCreate,
    HabitOut,
    HabitPatch,
    HistoryOut,
)
from app.services import habits as svc

router = APIRouter(prefix="/api/habits", tags=["habits"])


@router.get("", response_model=list[HabitOut])
async def list_habits(session: AsyncSession = Depends(get_session), today: date = Depends(get_today)):
    habits = await svc.list_active(session)
    dates = await svc.load_check_dates(session, [h.id for h in habits])
    return [svc.build_habit_out(h, dates[h.id], today) for h in habits]


@router.post("", response_model=HabitOut, status_code=201)
async def create_habit(
    payload: HabitCreate,
    session: AsyncSession = Depends(get_session),
    today: date = Depends(get_today),
):
    habit = await svc.create_habit(session, payload, today)
    return await svc.habit_out(session, habit, today)


@router.get("/day/{day}", response_model=DayOut)
async def read_day(
    day: str,
    session: AsyncSession = Depends(get_session),
    today: date = Depends(get_today),
):
    return await svc.build_day(session, parse_iso_date(day, "date"), today)


@router.patch("/{habit_id}", response_model=HabitOut)
async def update_habit(
    habit_id: int,
    payload: HabitPatch,
    session: AsyncSession = Depends(get_session),
    today: date = Depends(get_today),
):
    habit = await svc.get_habit(session, habit_id)
    habit = await svc.update_habit(session, habit, payload)
    return await svc.habit_out(session, habit, today)


@router.delete("/{habit_id}", status_code=204)
async def archive_habit(habit_id: int, session: AsyncSession = Depends(get_session)) -> None:
    habit = await svc.get_habit(session, habit_id)
    await svc.archive_habit(session, habit)


@router.put("/{habit_id}/checks/{day}", response_model=CheckOut)
async def put_check(
    habit_id: int,
    day: str,
    payload: CheckIn,
    session: AsyncSession = Depends(get_session),
    today: date = Depends(get_today),
):
    parsed = parse_iso_date(day, "date")
    habit = await svc.get_habit(session, habit_id)
    done = await svc.set_check(session, habit, parsed, payload.done, today)
    return CheckOut(habit_id=habit.id, date=parsed, done=done)


@router.get("/{habit_id}/history", response_model=HistoryOut)
async def read_history(
    habit_id: int,
    from_: str = Query(alias="from"),
    to: str = Query(),
    session: AsyncSession = Depends(get_session),
    today: date = Depends(get_today),
):
    start = parse_iso_date(from_, "from")
    end = parse_iso_date(to, "to")
    svc.validate_history_range(start, end)
    habit = await svc.get_habit(session, habit_id, include_archived=True)  # история архивных доступна
    return await svc.build_history(session, habit, start, end, today)