from datetime import date, timedelta

import pytest

from app import horoscope_templates as tpl
from app.errors import AppError
from app.services.horoscope import HOROSCOPE_RANGE_DAYS, generate_horoscope, validate_horoscope_date
from app.services.zodiac import ZODIAC_SIGNS

DAY = date(2026, 12, 12)
SIGNS = {s.id: s for s in ZODIAC_SIGNS}


def test_same_sign_and_date_give_same_result():
    assert generate_horoscope(SIGNS["leo"], DAY) == generate_horoscope(SIGNS["leo"], DAY)


def test_golden_values_are_stable_between_runs():
    # Значения посчитаны один раз и зафиксированы. С hash() вместо sha256 тест падал бы
    # при каждом новом запуске процесса: у строк там случайная «соль».
    aries = generate_horoscope(SIGNS["aries"], DAY)
    assert aries.general == "Овен, сегодня полезно ненадолго остановиться и взглянуть на свои планы со стороны."
    assert aries.lucky_number == 3
    assert aries.intention == "Я разрешаю себе отдыхать без чувства вины."
    assert generate_horoscope(SIGNS["taurus"], DAY).lucky_number == 6
    assert generate_horoscope(SIGNS["taurus"], DAY + timedelta(days=1)).lucky_number == 5


@pytest.mark.parametrize("sign", ZODIAC_SIGNS, ids=lambda s: s.id)
@pytest.mark.parametrize("day", [date(2025, 12, 12), date(2026, 2, 28), DAY, date(2027, 3, 1), date(2027, 12, 12)])
def test_every_sign_and_date_fill_all_fields(sign, day):
    c = generate_horoscope(sign, day)
    assert sign.name in c.general
    assert c.work in tpl.WORK
    assert c.relationships in tpl.RELATIONSHIPS
    assert c.health in tpl.HEALTH
    assert c.intention in tpl.INTENTIONS
    assert 1 <= c.lucky_number <= 9


def test_different_signs_give_different_results():
    results = {generate_horoscope(s, DAY) for s in ZODIAC_SIGNS}
    assert len(results) == 12


def test_different_dates_give_different_results():
    results = {generate_horoscope(SIGNS["taurus"], DAY + timedelta(days=i)) for i in range(30)}
    assert len(results) >= 25  # совпадения возможны, но редки


def test_lucky_number_uses_whole_range():
    numbers = {generate_horoscope(SIGNS["virgo"], DAY + timedelta(days=i)).lucky_number for i in range(-100, 100)}
    assert numbers == set(range(1, 10))


@pytest.mark.parametrize("offset", [-HOROSCOPE_RANGE_DAYS, 0, HOROSCOPE_RANGE_DAYS])
def test_range_boundaries_are_inclusive(offset):
    validate_horoscope_date(DAY + timedelta(days=offset), DAY)


@pytest.mark.parametrize("offset", [-HOROSCOPE_RANGE_DAYS - 1, HOROSCOPE_RANGE_DAYS + 1])
def test_outside_range_is_rejected(offset):
    with pytest.raises(AppError) as ei:
        validate_horoscope_date(DAY + timedelta(days=offset), DAY)
    assert (ei.value.code, ei.value.field, ei.value.status_code) == ("date_out_of_range", "date", 422)