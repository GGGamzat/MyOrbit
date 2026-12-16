import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from xml.etree.ElementTree import Element, ParseError

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring as safe_fromstring

from app.news_sources import MAX_ITEMS_PER_FEED, MAX_TITLE_LENGTH, MAX_URL_LENGTH, NewsSource

_ROOT_TAGS = {"rss", "feed", "rdf"}  # RSS 2.0, Atom, RSS 1.0 (RDF)
_ITEM_TAGS = {"item", "entry"}
_TRACKING_PARAMS = {"fbclid", "gclid", "yclid", "_openstat"}
_DEFAULT_PORTS = {"http": 80, "https": 443}


class FeedParseError(Exception):
    """Ответ не удалось превратить в список записей. Сообщение безопасно показывать пользователю."""


@dataclass(frozen=True, slots=True)
class RawNewsItem:
    url_hash: str
    title: str
    url: str
    source_id: str
    category: str
    published_at: datetime  # всегда aware, UTC


def _local(tag) -> str:
    """Имя тега без пространства имён и в нижнем регистре: «{ns}pubDate» → «pubdate»."""
    if not isinstance(tag, str):  # комментарии и инструкции обработки
        return ""
    return tag.rsplit("}", 1)[-1].lower()


def _first_text(entry: Element, names: tuple[str, ...]) -> str | None:
    """Текст первого непустого дочернего элемента; имена перебираются в порядке приоритета."""
    for name in names:
        for child in entry:
            if _local(child.tag) == name:
                text = "".join(child.itertext()).strip()
                if text:
                    return text
    return None


def _extract_link(entry: Element) -> str | None:
    """Atom: <link rel="alternate" href="..."/>. RSS: <link>текст</link>."""
    fallback: str | None = None
    for child in entry:
        if _local(child.tag) != "link":
            continue
        href = child.get("href")
        if href:
            if (child.get("rel") or "alternate").lower() == "alternate":
                return href.strip()
            continue  # self, replies, enclosure и т.п. нам не нужны
        text = (child.text or "").strip()
        if text and fallback is None:
            fallback = text
    return fallback


def _clean_title(raw: str | None) -> str | None:
    if not raw:
        return None
    title = " ".join(raw.split())
    if not title:
        return None
    if len(title) > MAX_TITLE_LENGTH:
        title = title[: MAX_TITLE_LENGTH - 1].rstrip() + "…"
    return title


def _parse_date(raw: str) -> datetime | None:
    raw = raw.strip()
    try:
        try:
            parsed = datetime.fromisoformat(raw)  # Atom и dc:date; в 3.11+ понимает суффикс «Z»
        except ValueError:
            parsed = parsedate_to_datetime(raw)  # RFC 822 из RSS pubDate
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)  # дата без пояса: считаем UTC
        return parsed.astimezone(timezone.utc)
    except (ValueError, TypeError, IndexError, OverflowError):
        return None


def is_safe_url(url: str | None) -> bool:
    """Только абсолютные http/https без логина и пароля. javascript:, data:, ftp: и относительные отбрасываются."""
    if not url or len(url) > MAX_URL_LENGTH:
        return False
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in url):
        return False
    try:
        parts = urlsplit(url)
        _ = parts.port  # некорректный порт бросает ValueError
    except ValueError:
        return False
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return False
    return not (parts.username or parts.password)


def normalize_url(url: str) -> str:
    """Каноническая форма для дедупликации: регистр схемы и хоста, порт по умолчанию, слэш в конце,
    фрагмент и трекинговые параметры (utm_*, fbclid, ...) не влияют на идентичность ссылки."""
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    if ":" in host:  # IPv6
        host = f"[{host}]"
    port = parts.port
    netloc = host if port is None or port == _DEFAULT_PORTS.get(scheme) else f"{host}:{port}"
    path = parts.path or "/"
    if len(path) > 1:
        path = path.rstrip("/") or "/"
    query = urlencode(
        sorted(
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
        )
    )
    return urlunsplit((scheme, netloc, path, query, ""))


def url_hash(url: str) -> str:
    return hashlib.sha256(normalize_url(url).encode("utf-8")).hexdigest()


def parse_feed(content: bytes, source: NewsSource, now: datetime) -> list[RawNewsItem]:
    """Разбирает RSS 2.0, RSS 1.0 (RDF) и Atom. Бросает FeedParseError, если это не лента.

    Запись отбрасывается без заголовка, без безопасной ссылки или без читаемой даты:
    дату мы не выдумываем, иначе «свежесть» в подборке была бы ложной.
    Из оставшихся берутся MAX_ITEMS_PER_FEED самых свежих.
    """
    try:
        root = safe_fromstring(content)  # defusedxml: сущности и внешние ссылки запрещены
    except (ParseError, DefusedXmlException) as exc:
        raise FeedParseError("Не удалось разобрать XML (повреждён или небезопасен)") from exc

    if _local(root.tag) not in _ROOT_TAGS:
        raise FeedParseError("Ответ не похож на RSS или Atom (например, страница-заглушка)")

    seen: set[str] = set()
    items: list[RawNewsItem] = []
    for entry in root.iter():
        if _local(entry.tag) not in _ITEM_TAGS:
            continue
        title = _clean_title(_first_text(entry, ("title",)))
        link = _extract_link(entry)
        if not title or not link:
            continue
        link = link.strip()
        if not is_safe_url(link):
            continue
        raw_date = _first_text(entry, ("published", "pubdate", "date", "updated"))
        published = _parse_date(raw_date) if raw_date else None
        if published is None:
            continue
        published = min(published, now)  # «дата из будущего» (сбитые часы у источника) считаем сегодняшней

        digest = url_hash(link)
        if digest in seen:
            continue
        seen.add(digest)
        items.append(
            RawNewsItem(
                url_hash=digest,
                title=title,
                url=link,
                source_id=source.id,
                category=source.category,
                published_at=published,
            )
        )

    items.sort(key=lambda i: (-i.published_at.timestamp(), i.url_hash))
    return items[:MAX_ITEMS_PER_FEED]