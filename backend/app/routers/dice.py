import random

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import get_rng
from app.entertainment import DEFAULT_DICE_SIDES
from app.schemas import DiceHistoryOut, DiceRollIn, DiceRollOut
from app.services import dice as svc

router = APIRouter(prefix="/api/dice", tags=["entertainment"])


@router.get("", response_model=DiceHistoryOut)
async def read_dice(session: AsyncSession = Depends(get_session)):
    return await svc.build_history(session)


@router.post("/roll", response_model=DiceRollOut, status_code=201)
async def roll_dice(
    payload: DiceRollIn | None = None,  # тело необязательно: без него бросается шестигранник
    session: AsyncSession = Depends(get_session),
    rng: random.Random = Depends(get_rng),
):
    sides = payload.sides if payload is not None else DEFAULT_DICE_SIDES
    return await svc.roll(session, sides, rng)