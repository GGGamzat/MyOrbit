import random

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.entertainment import DICE_HISTORY_LIMIT, DICE_SIDES
from app.models import DiceRoll
from app.schemas import DiceHistoryOut, DiceRollItem, DiceRollOut


async def roll(session: AsyncSession, sides: int, rng: random.Random) -> DiceRollOut:
    """Каждый бросок новый и сохраняется: ограничений на число бросков нет."""
    record = DiceRoll(sides=sides, result=rng.randint(1, sides))
    session.add(record)
    await session.commit()
    await session.refresh(record)  # подтягиваем id и created_at, выставленные БД
    return DiceRollOut.model_validate(record)


async def build_history(session: AsyncSession) -> DiceHistoryOut:
    # Новые первыми. Сортируем по id, а не по created_at: id строго растёт и не бывает «ничьих»
    rows = await session.scalars(select(DiceRoll).order_by(DiceRoll.id.desc()).limit(DICE_HISTORY_LIMIT))
    return DiceHistoryOut(
        limit=DICE_HISTORY_LIMIT,
        allowed_sides=list(DICE_SIDES),
        rolls=[DiceRollItem.model_validate(r) for r in rows],
    )