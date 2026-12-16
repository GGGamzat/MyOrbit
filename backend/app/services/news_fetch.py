import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime

import httpx

from app.news_sources import FETCH_TIMEOUT_SECONDS, MAX_FEED_BYTES, NewsSource
from app.services.news_parser import FeedParseError, RawNewsItem, parse_feed

logger = logging.getLogger(__name__)


class FeedFetchError(Exception):
    """Ожидаемая проблема с ответом источника. Сообщение безопасно показывать пользователю."""


@dataclass(frozen=True, slots=True)
class FetchResult:
    source: NewsSource
    items: tuple[RawNewsItem, ...]
    error: str | None  # None: лента загружена и разобрана (пустая лента тоже успех)

    @property
    def ok(self) -> bool:
        return self.error is None


async def _download(client: httpx.AsyncClient, url: str) -> bytes:
    """Потоковая загрузка с жёстким лимитом размера: читаем кусками и обрываем, как только лимит превышен.
    Лимит действует на уже распакованные данные, поэтому gzip-бомба тоже не пройдёт."""
    limit_mb = MAX_FEED_BYTES // (1024 * 1024)
    async with client.stream("GET", url) as response:
        if response.status_code != 200:
            raise FeedFetchError(f"HTTP {response.status_code}")
        declared = response.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > MAX_FEED_BYTES:
            raise FeedFetchError(f"Ответ слишком большой (лимит {limit_mb} МБ)")
        buffer = bytearray()
        async for chunk in response.aiter_bytes():
            buffer.extend(chunk)
            if len(buffer) > MAX_FEED_BYTES:
                raise FeedFetchError(f"Ответ слишком большой (лимит {limit_mb} МБ)")
    return bytes(buffer)


async def fetch_source(client: httpx.AsyncClient, source: NewsSource, now: datetime) -> FetchResult:
    """Загружает и разбирает одну ленту. Никогда не бросает исключений наружу (кроме отмены задачи):
    любой сбой превращается в FetchResult с текстом ошибки, поэтому одна лента не ломает остальные."""
    try:
        # Таймаут httpx действует на каждую фазу отдельно; общий дедлайн не даёт «капельному» серверу держать запрос вечно
        async with asyncio.timeout(FETCH_TIMEOUT_SECONDS):
            content = await _download(client, source.url)
        items = parse_feed(content, source, now)
        return FetchResult(source, tuple(items), None)
    except (FeedFetchError, FeedParseError) as exc:
        error = str(exc)
    except (TimeoutError, httpx.TimeoutException):
        error = f"Превышено время ожидания ({FETCH_TIMEOUT_SECONDS:g} с)"
    except httpx.HTTPError as exc:
        error = f"Сетевая ошибка ({type(exc).__name__})"
    except Exception:  # noqa: BLE001  (граница изоляции: неизвестный сбой не должен ронять остальные ленты)
        logger.exception("Непредвиденная ошибка при загрузке ленты %s", source.id)
        error = "Непредвиденная ошибка при загрузке"
    logger.warning("Лента %s недоступна: %s", source.id, error)
    return FetchResult(source, (), error)


async def fetch_all(
    client: httpx.AsyncClient, sources: tuple[NewsSource, ...], now: datetime
) -> list[FetchResult]:
    """Все ленты параллельно; порядок результатов совпадает с порядком `sources`."""
    return list(await asyncio.gather(*(fetch_source(client, s, now) for s in sources)))