from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date

_MONTHS_GEN = (
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)


@dataclass(frozen=True, slots=True)
class ZodiacSign:
    id: str
    name: str
    symbol: str
    start: tuple[int, int]  # (месяц, день), включительно
    end: tuple[int, int]    # (месяц, день), включительно

    def contains(self, month: int, day: int) -> bool:
        key = (month, day)
        if self.start <= self.end:
            return self.start <= key <= self.end
        # Диапазон переходит через Новый год (Козерог)
        return key >= self.start or key <= self.end

    @property
    def date_range(self) -> str:
        (sm, sd), (em, ed) = self.start, self.end
        return f"{sd} {_MONTHS_GEN[sm - 1]} — {ed} {_MONTHS_GEN[em - 1]}"


ZODIAC_SIGNS: tuple[ZodiacSign, ...] = (
    ZodiacSign("aries", "Овен", "♈", (3, 21), (4, 19)),
    ZodiacSign("taurus", "Телец", "♉", (4, 20), (5, 20)),
    ZodiacSign("gemini", "Близнецы", "♊", (5, 21), (6, 20)),
    ZodiacSign("cancer", "Рак", "♋", (6, 21), (7, 22)),
    ZodiacSign("leo", "Лев", "♌", (7, 23), (8, 22)),
    ZodiacSign("virgo", "Дева", "♍", (8, 23), (9, 22)),
    ZodiacSign("libra", "Весы", "♎", (9, 23), (10, 22)),
    ZodiacSign("scorpio", "Скорпион", "♏", (10, 23), (11, 21)),
    ZodiacSign("sagittarius", "Стрелец", "♐", (11, 22), (12, 21)),
    ZodiacSign("capricorn", "Козерог", "♑", (12, 22), (1, 19)),
    ZodiacSign("aquarius", "Водолей", "♒", (1, 20), (2, 18)),
    ZodiacSign("pisces", "Рыбы", "♓", (2, 19), (3, 20)),
)


def zodiac_sign(birth_date: date) -> ZodiacSign:
    """Знак по календарной дате. Год не влияет, 29 февраля попадает в Рыб."""
    for sign in ZODIAC_SIGNS:
        if sign.contains(birth_date.month, birth_date.day):
            return sign
    raise RuntimeError(f"Zodiac table has a gap at {birth_date:%m-%d}")  # недостижимо при целой таблице


def calculate_age(birth_date: date, today: date) -> int:
    """Полных лет на дату `today`.

    Для рождённых 29 февраля в невисокосный год день рождения наступает 1 марта:
    сравнение (месяц, день) даёт это естественным образом.
    """
    if birth_date > today:
        raise ValueError("birth_date is in the future")
    years = today.year - birth_date.year
    if (today.month, today.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years


def birthday_in_year(birth_date: date, year: int) -> date:
    """Дата дня рождения в заданном году (29 февраля → 1 марта в невисокосный год)."""
    if birth_date.month == 2 and birth_date.day == 29 and not calendar.isleap(year):
        return date(year, 3, 1)
    return date(year, birth_date.month, birth_date.day)


@dataclass(frozen=True, slots=True)
class BirthdayInfo:
    next_date: date
    days_until: int
    is_today: bool
    is_tomorrow: bool


def birthday_info(birth_date: date, today: date) -> BirthdayInfo:
    """Ближайший день рождения: сегодняшний считается ближайшим (days_until = 0)."""
    candidate = birthday_in_year(birth_date, today.year)
    if candidate < today:
        candidate = birthday_in_year(birth_date, today.year + 1)
    days = (candidate - today).days
    return BirthdayInfo(next_date=candidate, days_until=days, is_today=days == 0, is_tomorrow=days == 1)