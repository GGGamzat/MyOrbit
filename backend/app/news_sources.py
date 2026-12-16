from dataclasses import dataclass
from datetime import timedelta
from typing import Final

from app.interests import INTEREST_IDS


@dataclass(frozen=True, slots=True)
class NewsSource:
    id: str        # стабильный идентификатор: хранится в БД, поэтому после ввода в работу не переименовывайте
    title: str
    url: str       # URL RSS/Atom-ленты
    category: str  # id из app/interests.py
    language: str


# ВАЖНО: адреса записаны по памяти и из чата не проверялись. Лента может переехать или закрыться;
# её недоступность штатное состояние (статус error в /api/news), а не сбой системы.
SOURCES: Final[tuple[NewsSource, ...]] = (
    NewsSource("habr-news", "Хабр: новости", "https://habr.com/ru/rss/news/", "technology", "ru"),
    NewsSource("3dnews", "3DNews", "https://3dnews.ru/news/rss/", "technology", "ru"),
    NewsSource("nplus1", "N+1", "https://nplus1.ru/rss", "science", "ru"),
    NewsSource("naked-science", "Naked Science", "https://naked-science.ru/feed", "science", "ru"),
    NewsSource("rbc", "РБК", "https://rssexport.rbc.ru/rbcnews/news/30/full.rss", "economy", "ru"),
    NewsSource(
        "kommersant-politics",
        "Коммерсантъ: политика",
        "https://www.kommersant.ru/RSS/section-politics.xml",
        "politics",
        "ru",
    ),
    NewsSource("sports-ru", "Sports.ru", "https://www.sports.ru/rss/main.xml", "sport", "ru"),
    NewsSource("gorky", "Горький", "https://gorky.media/feed/", "culture", "ru"),
    NewsSource(
        "un-health",
        "Новости ООН: здоровье",
        "https://news.un.org/feed/subscribe/ru/news/topic/health/feed/rss.xml",
        "health",
        "ru",
    ),
    NewsSource("bbc-russian", "Русская служба Би-би-си", "https://feeds.bbci.co.uk/russian/rss.xml", "world", "ru"),
    NewsSource("dw-russian", "Deutsche Welle (рус.)", "https://rss.dw.com/rdf/rss-ru-all", "world", "ru"),
)

SOURCE_BY_ID: Final[dict[str, NewsSource]] = {s.id: s for s in SOURCES}


def _validate_sources() -> None:
    """Ошибка в справочнике должна ронять приложение при старте, а не проявляться странной выдачей."""
    if len(SOURCE_BY_ID) != len(SOURCES):
        raise ValueError("В news_sources.SOURCES есть повторяющиеся id")
    for s in SOURCES:
        if s.category not in INTEREST_IDS:
            raise ValueError(f"Лента {s.id}: неизвестная категория {s.category!r}")
        if not s.url.startswith(("http://", "https://")):
            raise ValueError(f"Лента {s.id}: URL должен начинаться с http:// или https://")


_validate_sources()

# ---------- Параметры загрузки и хранения ----------
FETCH_TIMEOUT_SECONDS: Final[float] = 5.0
MAX_FEED_BYTES: Final[int] = 2 * 1024 * 1024
MAX_ITEMS_PER_FEED: Final[int] = 30
MAX_TITLE_LENGTH: Final[int] = 300
MAX_URL_LENGTH: Final[int] = 2048
USER_AGENT: Final[str] = "MyOrbit/0.4 (personal news dashboard; RSS reader; titles and links only)"

NEWS_RETENTION: Final[timedelta] = timedelta(days=7)
REFRESH_COOLDOWN: Final[timedelta] = timedelta(seconds=60)
MAX_CANDIDATES: Final[int] = 1000  # предохранитель на размер выборки из БД

# ---------- Параметры выдачи ----------
DEFAULT_NEWS_LIMIT: Final[int] = 20
MAX_NEWS_LIMIT: Final[int] = 50

NEWS_ATTRIBUTION: Final[str] = (
    "Заголовки и ссылки получены из открытых RSS/Atom-лент указанных источников. "
    "Тексты статей не сохраняются: чтобы прочитать новость, откройте её на сайте источника."
)