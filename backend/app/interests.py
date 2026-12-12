from typing import Final

# Единственный источник правды по категориям: валидация, API и (позже) подбор новостей берут их отсюда
INTERESTS: Final[tuple[dict[str, str], ...]] = (
    {"id": "technology", "title": "Технологии"},
    {"id": "science", "title": "Наука"},
    {"id": "economy", "title": "Экономика"},
    {"id": "sport", "title": "Спорт"},
    {"id": "culture", "title": "Культура"},
    {"id": "health", "title": "Здоровье"},
    {"id": "world", "title": "В мире"},
    {"id": "politics", "title": "Политика"},
)

INTEREST_IDS: Final[frozenset[str]] = frozenset(i["id"] for i in INTERESTS)
MAX_INTERESTS: Final[int] = 8