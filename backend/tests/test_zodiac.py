from datetime import date, timedelta

import pytest

from app.services.zodiac import birthday_info, calculate_age, zodiac_sign

# Границы заданы вручную, а не взяты из таблицы, чтобы тест не был тавтологией
SIGN_BOUNDARIES = [
    (1, 20, "aquarius"), (2, 18, "aquarius"),
    (2, 19, "pisces"), (3, 20, "pisces"),
    (3, 21, "aries"), (4, 19, "aries"),
    (4, 20, "taurus"), (5, 20, "taurus"),
    (5, 21, "gemini"), (6, 20, "gemini"),
    (6, 21, "cancer"), (7, 22, "cancer"),
    (7, 23, "leo"), (8, 22, "leo"),
    (8, 23, "virgo"), (9, 22, "virgo"),
    (9, 23, "libra"), (10, 22, "libra"),
    (10, 23, "scorpio"), (11, 21, "scorpio"),
    (11, 22, "sagittarius"), (12, 21, "sagittarius"),
    (12, 22, "capricorn"), (1, 19, "capricorn"),
    (1, 1, "capricorn"), (12, 31, "capricorn"),
]


@pytest.mark.parametrize("month,day,expected", SIGN_BOUNDARIES)
def test_zodiac_boundaries(month, day, expected):
    assert zodiac_sign(date(2001, month, day)).id == expected


def test_zodiac_feb_29_is_pisces():
    assert zodiac_sign(date(2000, 2, 29)).id == "pisces"


def test_zodiac_covers_every_day_of_year():
    day = date(2000, 1, 1)  # високосный год: есть и 29 февраля
    while day.year == 2000:
        assert zodiac_sign(day) is not None
        day += timedelta(days=1)


def test_zodiac_structure():
    sign = zodiac_sign(date(1990, 4, 1))
    assert (sign.id, sign.name, sign.symbol) == ("aries", "Овен", "♈")
    assert sign.date_range == "21 марта — 19 апреля"
    assert zodiac_sign(date(1990, 1, 1)).date_range == "22 декабря — 19 января"


@pytest.mark.parametrize(
    "birth,today,expected",
    [
        (date(2000, 5, 15), date(2026, 5, 14), 25),  # за день до ДР
        (date(2000, 5, 15), date(2026, 5, 15), 26),  # в день ДР
        (date(2000, 5, 15), date(2026, 5, 16), 26),  # после ДР
        (date(2026, 12, 12), date(2026, 12, 12), 0),  # родился сегодня
        (date(2000, 2, 29), date(2023, 2, 28), 22),  # 29 февраля, невисокосный год: ещё не ДР
        (date(2000, 2, 29), date(2023, 3, 1), 23),   # ДР считается 1 марта
        (date(2000, 2, 29), date(2024, 2, 28), 23),
        (date(2000, 2, 29), date(2024, 2, 29), 24),  # високосный: настоящий ДР
    ],
)
def test_calculate_age(birth, today, expected):
    assert calculate_age(birth, today) == expected


def test_calculate_age_rejects_future_birth():
    with pytest.raises(ValueError):
        calculate_age(date(2030, 1, 1), date(2026, 12, 12))


def test_birthday_today_and_tomorrow():
    birth = date(1990, 12, 12)
    today_info = birthday_info(birth, date(2026, 12, 12))
    assert (today_info.days_until, today_info.is_today, today_info.is_tomorrow) == (0, True, False)
    assert today_info.next_date == date(2026, 12, 12)

    tomorrow_info = birthday_info(birth, date(2026, 12, 11))
    assert (tomorrow_info.days_until, tomorrow_info.is_today, tomorrow_info.is_tomorrow) == (1, False, True)


def test_birthday_already_passed_goes_to_next_year():
    info = birthday_info(date(1990, 1, 10), date(2026, 12, 12))
    assert info.next_date == date(2027, 1, 10)
    assert info.days_until == 29


def test_birthday_feb_29_in_non_leap_year():
    birth = date(2000, 2, 29)
    info = birthday_info(birth, date(2027, 2, 28))
    assert info.next_date == date(2027, 3, 1)
    assert info.is_tomorrow is True
    # В високосный год отмечаем настоящую дату
    assert birthday_info(birth, date(2028, 2, 28)).next_date == date(2028, 2, 29)
    # Перенос через год
    assert birthday_info(birth, date(2026, 12, 12)).next_date == date(2027, 3, 1)