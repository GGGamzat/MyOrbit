import asyncio
import os
import random
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape

import asyncpg
import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app import models  # noqa: F401  (регистрирует таблицы в metadata)
from app.config import settings
from app.db import Base, get_session
from app.deps import get_http_client, get_now, get_rng, get_today
from app.main import app
from app.news_sources import SOURCES

FIXED_TODAY = date(2026, 12, 12)
NEWS_NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)  # «сейчас» для новостей: ровно полдень
FIXTURES_DIR = Path(__file__).parent / "fixtures"


def rss_xml(items: list[tuple[str, str, datetime]]) -> bytes:
    """Минимальная RSS-лента из (заголовок, ссылка, время публикации)."""
    body = "".join(
        f"<item><title>{escape(title)}</title><link>{escape(link)}</link>"
        f"<pubDate>{format_datetime(published)}</pubDate></item>"
        for title, link, published in items
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<rss version="2.0"><channel><title>t</title>{body}</channel></rss>'
    ).encode("utf-8")


class FeedServer:
    """Подмена сети для httpx.MockTransport: что отвечать на каждый URL ленты и сколько было запросов.
    URL, для которого ответ не задан, ведёт себя как недоступный источник (ConnectError):
    тесты не могут случайно сходить в реальную сеть."""

    def __init__(self) -> None:
        self._routes: dict[str, tuple[int, bytes] | Exception] = {}
        self.calls: list[str] = []

    @staticmethod
    def _key(url: str) -> str:
        return str(httpx.URL(url))

    def serve(self, url: str, content: bytes | str, status: int = 200) -> None:
        data = content.encode("utf-8") if isinstance(content, str) else content
        self._routes[self._key(url)] = (status, data)

    def fail(self, url: str, exc: Exception | None = None) -> None:
        self._routes[self._key(url)] = exc or httpx.ConnectError("сеть недоступна")

    def fail_all(self) -> None:
        for source in SOURCES:
            self.fail(source.url)

    def handle(self, request: httpx.Request) -> httpx.Response:
        key = str(request.url)
        self.calls.append(key)
        route = self._routes.get(key)
        if route is None:
            raise httpx.ConnectError("сеть недоступна")
        if isinstance(route, Exception):
            raise route
        status, data = route
        return httpx.Response(status, content=data)


class SequenceRng:
    """Подмена random.Random: отдаёт заранее заданные значения и запоминает вызовы.

    Падает, если значения кончились или вышли за границы запроса: так тест замечает,
    что приложение обратилось к rng лишний раз или с неверными аргументами.
    """

    def __init__(self, values):
        self._values = list(values)
        self.calls: list[tuple] = []

    def _next(self) -> int:
        if not self._values:
            raise AssertionError("SequenceRng: значения закончились, rng вызван больше раз, чем ожидалось")
        return self._values.pop(0)

    def randrange(self, n: int) -> int:
        self.calls.append(("randrange", n))
        value = self._next()
        assert 0 <= value < n, f"randrange({n}) получил {value}"
        return value

    def randint(self, a: int, b: int) -> int:
        self.calls.append(("randint", a, b))
        value = self._next()
        assert a <= value <= b, f"randint({a}, {b}) получил {value}"
        return value


def _test_db_url() -> URL:
    explicit = os.getenv("TEST_DATABASE_URL")
    if explicit:
        return make_url(explicit)
    base = make_url(settings.database_url)
    return base.set(database=f"{base.database}_test")


async def _ensure_database(url: URL) -> None:
    admin = url.set(drivername="postgresql", database="postgres")
    conn = await asyncpg.connect(admin.render_as_string(hide_password=False))
    try:
        exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", url.database)
        if not exists:
            await conn.execute(f'CREATE DATABASE "{url.database}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session")
def test_db_url() -> URL:
    url = _test_db_url()
    # Предохранитель: drop_all никогда не должен дотянуться до рабочей базы
    assert url.database and url.database.endswith("_test"), "Тестовая БД должна называться *_test"
    asyncio.run(_ensure_database(url))
    return url


@pytest_asyncio.fixture
async def engine(test_db_url):
    eng = create_async_engine(test_db_url, poolclass=NullPool)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def feed_server():
    """Mock-сеть для лент. По умолчанию все ленты недоступны; ответы задаёт тест."""
    server = FeedServer()
    http = httpx.AsyncClient(transport=httpx.MockTransport(server.handle))
    app.dependency_overrides[get_http_client] = lambda: http
    yield server
    await http.aclose()


@pytest_asyncio.fixture
async def client(engine, feed_server):
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def override_session():
        async with maker() as session:
            yield session

    # По умолчанию случайность детерминирована (один экземпляр на тест): прогон не «плавает».
    # Точные значения задаёт фикстура seq_rng.
    default_rng = random.Random(12345)

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_today] = lambda: FIXED_TODAY
    app.dependency_overrides[get_now] = lambda: NEWS_NOW
    app.dependency_overrides[get_rng] = lambda: default_rng
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def set_today():
    """Переключает «сегодня» посреди теста: создать привычку «в прошлом», потом вернуться к настоящему."""

    def _set(day: date) -> None:
        app.dependency_overrides[get_today] = lambda: day

    return _set


@pytest.fixture
def seq_rng():
    """seq_rng(3, 7): следующие вызовы rng вернут 3, затем 7. Возвращает объект с журналом `calls`."""

    def _make(*values: int) -> SequenceRng:
        rng = SequenceRng(values)
        app.dependency_overrides[get_rng] = lambda: rng
        return rng

    return _make


@pytest.fixture
def make_habit(client):
    async def _make(title: str = "Пить воду", **extra):
        r = await client.post("/api/habits", json={"title": title, **extra})
        assert r.status_code == 201, r.text
        return r.json()

    return _make


@pytest.fixture
def make_profile(client):
    async def _make(birth_date: str = "2000-05-15", interests: list[str] | None = None):
        r = await client.put("/api/profile", json={"birth_date": birth_date, "interests": interests or []})
        assert r.status_code == 200, r.text
        return r.json()

    return _make


@pytest.fixture
def check(client):
    async def _check(habit_id: int, day: str, done: bool = True):
        return await client.put(f"/api/habits/{habit_id}/checks/{day}", json={"done": done})

    return _check


@pytest.fixture
def news_now() -> datetime:
    return NEWS_NOW


@pytest.fixture
def set_now():
    """Двигает «сейчас» для новостей: проверка TTL, cooldown и устаревшего кэша."""

    def _set(moment: datetime) -> None:
        app.dependency_overrides[get_now] = lambda: moment

    return _set


@pytest.fixture
def make_rss():
    return rss_xml


@pytest.fixture
def fixture_bytes():
    def _load(name: str) -> bytes:
        return (FIXTURES_DIR / name).read_bytes()

    return _load


@pytest.fixture
def serve_feed(feed_server):
    """serve_feed(источник, ("slug", возраст_в_минутах), ...): лента с записями «<id>:<slug>»."""

    def _serve(source, *entries: tuple[str, int]) -> None:
        feed_server.serve(
            source.url,
            rss_xml(
                [
                    (f"{source.id}:{slug}", f"https://news.test/{source.id}/{slug}", NEWS_NOW - timedelta(minutes=age))
                    for slug, age in entries
                ]
            ),
        )

    return _serve