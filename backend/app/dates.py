import re
from datetime import date

from app.errors import AppError

# re.ASCII: иначе \d принимает и нелатинские цифры
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)


def parse_iso_date(value: str, field: str) -> date:
    """Строго ГГГГ-ММ-ДД, как и дата рождения в профиле. Для дат из пути и query-параметров."""
    if _ISO_DATE.fullmatch(value):
        try:
            return date.fromisoformat(value)
        except ValueError:  # например, 2026-02-30
            pass
    raise AppError(
        "invalid_date_format",
        "Дата должна быть в формате ГГГГ-ММ-ДД и существовать в календаре",
        field,
        status_code=422,
    )