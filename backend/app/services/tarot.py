import random
from datetime import date

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import TarotDraw
from app.schemas import TarotCardOut, TarotDayOut, TarotDrawOut
from app.tarot import TAROT_BY_ID, TAROT_DECK, TarotCard


def pick_card(rng: random.Random) -> TarotCard:
    return TAROT_DECK[rng.randrange(len(TAROT_DECK))]


def validate_draw_date(day: date, today: date) -> None:
    if day > today:
        raise AppError(
            "draw_date_in_future",
            "Карту можно вытянуть только на сегодня или на прошедший день",
            "date",
            status_code=422,
        )


async def get_draw(session: AsyncSession, day: date) -> TarotDraw | None:
    return await session.scalar(select(TarotDraw).where(TarotDraw.date == day))


async def draw_card(session: AsyncSession, day: date, rng: random.Random) -> tuple[TarotDraw, bool]:
    """Вытягивает карту на день. Возвращает (запись, already_drawn).

    1. Быстрый путь: карта уже есть, rng не трогаем.
    2. Иначе INSERT ... ON CONFLICT DO NOTHING: если два запроса пришли одновременно, вставку
       выполнит один, второй увидит конфликт по uq_tarot_draws_date и прочитает чужую карту.
       Схемы «проверил — вставил» с гонкой здесь нет.
    """
    existing = await get_draw(session, day)
    if existing is not None:
        return existing, True

    card = pick_card(rng)
    stmt = (
        pg_insert(TarotDraw)
        .values(date=day, card_id=card.id)
        .on_conflict_do_nothing(index_elements=["date"])
        .returning(TarotDraw.id)
    )
    inserted_id = await session.scalar(stmt)  # None, если строку успел вставить другой запрос
    await session.commit()

    draw = await get_draw(session, day)
    assert draw is not None
    return draw, inserted_id is None


def _card_out(card_id: int) -> TarotCardOut:
    card = TAROT_BY_ID[card_id]
    return TarotCardOut(id=card.id, name=card.name, meaning=card.meaning)


def build_day_out(day: date, draw: TarotDraw | None, today: date) -> TarotDayOut:
    return TarotDayOut(
        date=day,
        card=_card_out(draw.card_id) if draw else None,
        drawn_at=draw.created_at if draw else None,
        can_draw=draw is None and day <= today,
    )


def build_draw_out(day: date, draw: TarotDraw, already_drawn: bool) -> TarotDrawOut:
    return TarotDrawOut(
        date=day,
        card=_card_out(draw.card_id),
        drawn_at=draw.created_at,
        already_drawn=already_drawn,
    )