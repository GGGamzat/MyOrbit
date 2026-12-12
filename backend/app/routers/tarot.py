import random
from datetime import date

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.dates import parse_iso_date
from app.db import get_session
from app.deps import get_rng, get_today
from app.schemas import TarotDayOut, TarotDrawOut
from app.services import tarot as svc

router = APIRouter(prefix="/api/tarot", tags=["entertainment"])


@router.get("/{day}", response_model=TarotDayOut)
async def read_tarot(
    day: str,
    session: AsyncSession = Depends(get_session),
    today: date = Depends(get_today),
):
    parsed = parse_iso_date(day, "date")
    draw = await svc.get_draw(session, parsed)
    return svc.build_day_out(parsed, draw, today)


@router.post("/{day}/draw", response_model=TarotDrawOut, status_code=201)
async def draw_tarot(
    day: str,
    response: Response,
    session: AsyncSession = Depends(get_session),
    today: date = Depends(get_today),
    rng: random.Random = Depends(get_rng),
):
    parsed = parse_iso_date(day, "date")
    svc.validate_draw_date(parsed, today)
    draw, already_drawn = await svc.draw_card(session, parsed, rng)
    if already_drawn:
        response.status_code = 200  # новая карта не создавалась
    return svc.build_draw_out(parsed, draw, already_drawn)