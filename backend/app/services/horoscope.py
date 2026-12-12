from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, timedelta

from app import horoscope_templates as tpl
from app.errors import AppError
from app.schemas import HoroscopeAreaOut, HoroscopeOut, HoroscopeSignOut
from app.services.zodiac import ZodiacSign

HOROSCOPE_RANGE_DAYS = 365


def validate_horoscope_date(day: date, today: date) -> None:
    """Допустимы даты от «сегодня − 365» до «сегодня + 365» включительно."""
    low = today - timedelta(days=HOROSCOPE_RANGE_DAYS)
    high = today + timedelta(days=HOROSCOPE_RANGE_DAYS)
    if not low <= day <= high:
        raise AppError(
            "date_out_of_range",
            f"Гороскоп доступен на даты в пределах {HOROSCOPE_RANGE_DAYS} дней от сегодняшнего дня",
            "date",
            status_code=422,
        )


@dataclass(frozen=True, slots=True)
class HoroscopeContent:
    general: str
    work: str
    relationships: str
    health: str
    lucky_number: int  # 1..9
    intention: str


def _digest(sign_id: str, day: date, slot: str) -> int:
    """Стабильное число по (знак, дата, слот).

    Используем sha256, а не встроенный hash(): hash() строк меняется между запусками
    процесса (PYTHONHASHSEED), и «тот же день» давал бы разные тексты после перезапуска.
    Слот в ключе делает выбор в каждом разделе независимым от остальных.
    """
    raw = f"{sign_id}|{day.isoformat()}|{slot}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(raw).digest()[:8], "big")


def _pick(options: tuple[str, ...], sign_id: str, day: date, slot: str) -> str:
    return options[_digest(sign_id, day, slot) % len(options)]


def generate_horoscope(sign: ZodiacSign, day: date) -> HoroscopeContent:
    """Чистая функция: результат зависит только от знака и даты, не от «сегодня» и не от случайности."""
    return HoroscopeContent(
        general=_pick(tpl.GENERAL, sign.id, day, "general").format(sign=sign.name),
        work=_pick(tpl.WORK, sign.id, day, "work"),
        relationships=_pick(tpl.RELATIONSHIPS, sign.id, day, "relationships"),
        health=_pick(tpl.HEALTH, sign.id, day, "health"),
        lucky_number=_digest(sign.id, day, "lucky") % 9 + 1,
        intention=_pick(tpl.INTENTIONS, sign.id, day, "intention"),
    )


def build_horoscope_out(sign: ZodiacSign, day: date) -> HoroscopeOut:
    content = generate_horoscope(sign, day)
    return HoroscopeOut(
        date=day,
        sign=HoroscopeSignOut(id=sign.id, name=sign.name, symbol=sign.symbol),
        general=content.general,
        areas=[
            HoroscopeAreaOut(id="work", title="Работа", text=content.work),
            HoroscopeAreaOut(id="relationships", title="Отношения", text=content.relationships),
            HoroscopeAreaOut(id="health", title="Самочувствие", text=content.health),
        ],
        lucky_number=content.lucky_number,
        intention=content.intention,
    )