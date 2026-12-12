from datetime import date

import pytest
from pydantic import ValidationError

from app.errors import AppError, DomainValueError
from app.schemas import ProfileIn
from app.services.profile import validate_birth_date

TODAY = date(2026, 12, 12)


def _domain_error(exc: ValidationError) -> DomainValueError:
    return exc.errors()[0]["ctx"]["error"]


def test_valid_payload():
    p = ProfileIn(birth_date="2000-05-15", interests=["sport", "science"])
    assert p.birth_date == date(2000, 5, 15)
    assert p.interests == ["sport", "science"]


@pytest.mark.parametrize("bad", ["15.05.2000", "2000-5-15", "20000515", "2000-02-30", "", None, 123])
def test_invalid_date_format(bad):
    with pytest.raises(ValidationError) as ei:
        ProfileIn(birth_date=bad, interests=[])
    assert _domain_error(ei.value).code == "invalid_birth_date_format"


def test_unknown_interest():
    with pytest.raises(ValidationError) as ei:
        ProfileIn(birth_date="2000-05-15", interests=["astrology"])
    err = _domain_error(ei.value)
    assert (err.code, err.field) == ("unknown_interest", "interests")


def test_duplicate_interests():
    with pytest.raises(ValidationError) as ei:
        ProfileIn(birth_date="2000-05-15", interests=["sport", "sport"])
    assert _domain_error(ei.value).code == "duplicate_interests"


def test_too_many_interests():
    with pytest.raises(ValidationError) as ei:
        ProfileIn(birth_date="2000-05-15", interests=["sport"] * 9)
    assert _domain_error(ei.value).code == "too_many_interests"


def test_birth_date_in_future():
    with pytest.raises(AppError) as ei:
        validate_birth_date(date(2026, 12, 13), TODAY)
    assert ei.value.code == "birth_date_in_future"


def test_birth_date_today_is_ok():
    validate_birth_date(TODAY, TODAY)


def test_birth_date_too_old_boundaries():
    validate_birth_date(date(1906, 12, 12), TODAY)  # ровно 120 лет: можно
    validate_birth_date(date(1905, 12, 13), TODAY)  # 120 лет, завтра исполнится 121: можно
    with pytest.raises(AppError) as ei:
        validate_birth_date(date(1905, 12, 12), TODAY)  # 121 год
    assert ei.value.code == "birth_date_too_old"