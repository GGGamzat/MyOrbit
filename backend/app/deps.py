import random
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import httpx

from app.config import settings
from app.news_sources import FETCH_TIMEOUT_SECONDS, USER_AGENT

# Один экземпляр на процесс: SystemRandom берёт случайность у ОС (os.urandom), своего состояния нет
_system_rng = random.SystemRandom()

_http_client: httpx.AsyncClient | None = None


def get_today() -> date:
    """«Сегодня» в настроенном часовом поясе. В тестах подменяется через dependency_overrides."""
    return datetime.now(ZoneInfo(settings.timezone)).date()


def get_now() -> datetime:
    """Текущий момент (aware, UTC) для TTL кэша, свежести новостей и cooldown. В тестах подменяется."""
    return datetime.now(timezone.utc)


def get_rng() -> random.Random:
    """Источник случайности для Таро и кубика. В тестах подменяется детерминированным."""
    return _system_rng


async def get_http_client() -> httpx.AsyncClient:
    """Общий HTTP-клиент для загрузки лент. В тестах подменяется клиентом с httpx.MockTransport.

    Создаётся лениво и закрывается в lifespan приложения. Функция async, чтобы выполняться в
    event loop, а не в пуле потоков: иначе два запроса могли бы создать два клиента.
    """
    global _http_client
    if _http_client is None:
        _http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(FETCH_TIMEOUT_SECONDS),
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, text/xml;q=0.8, */*;q=0.5",
            },
            follow_redirects=True,
            max_redirects=3,
        )
    return _http_client


async def close_http_client() -> None:
    global _http_client
    if _http_client is not None:
        await _http_client.aclose()
        _http_client = None