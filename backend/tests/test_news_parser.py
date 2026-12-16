from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

import pytest

from app.news_sources import MAX_ITEMS_PER_FEED, MAX_TITLE_LENGTH, NewsSource
from app.services.news_parser import FeedParseError, is_safe_url, normalize_url, parse_feed, url_hash

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
SOURCE = NewsSource("test-feed", "Тестовая лента", "https://news.test/rss", "technology", "ru")


def _load(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _utc(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, 12, hour, minute, tzinfo=timezone.utc)


def test_rss_is_parsed_with_cdata_whitespace_and_timezones():
    items = parse_feed(_load("rss_sample.xml"), SOURCE, NOW)
    assert [(i.title, i.published_at) for i in items] == [
        ("Дата из будущего", NOW),  # дата из будущего подрезана до «сейчас»
        ("Учёные нашли новую «экзопланету»", _utc(11, 30)),  # 14:30 +0300 → 11:30 UTC, пробелы схлопнуты
        ("Новый процессор вышел на рынок", _utc(10)),
    ]
    assert {i.source_id for i in items} == {"test-feed"}
    assert {i.category for i in items} == {"technology"}
    assert all(i.published_at.tzinfo is not None for i in items)


def test_items_without_title_link_date_or_with_unsafe_links_are_dropped():
    urls = {i.url for i in parse_feed(_load("rss_sample.xml"), SOURCE, NOW)}
    assert urls == {
        "https://news.test/a/future",
        "https://news.test/a/2",
        "https://news.test/a/1?utm_source=rss&utm_medium=feed",
    }  # нет заголовка, нет ссылки, javascript:, ftp:, нет даты: все отброшены


def test_duplicates_are_removed_by_normalized_url():
    items = parse_feed(_load("rss_sample.xml"), SOURCE, NOW)
    titles = [i.title for i in items]
    assert "Новый процессор вышел на рынок" in titles  # первая запись остаётся
    assert "Дубль первой новости" not in titles  # та же ссылка: другой регистр, порт, слэш, #якорь


def test_atom_prefers_alternate_link_and_falls_back_to_updated():
    items = parse_feed(_load("atom_sample.xml"), SOURCE, NOW)
    assert [(i.title, i.url, i.published_at) for i in items] == [
        ("Атом: только updated", "https://atom.test/p/2", _utc(10, 30)),  # 12:30 +02:00
        ("Атом: первая запись", "https://atom.test/p/1", _utc(9)),  # rel="replies" проигнорирован
    ]


def test_rss_1_0_rdf_is_supported():
    items = parse_feed(_load("rdf_sample.xml"), SOURCE, NOW)
    assert [(i.title, i.url, i.published_at) for i in items] == [("RDF-новость", "https://rdf.test/n/1", _utc(8))]


ENTITY_BOMB = (
    b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]>'
    b"<rss><channel><item><title>&b;</title><link>https://x.test/1</link></channel></rss>"
)


@pytest.mark.parametrize(
    "content",
    [
        _load("broken_feed.xml"),
        b"not xml at all",
        b"",
        ENTITY_BOMB,  # расширение сущностей запрещено defusedxml
        "<html><body>Подтвердите, что вы не робот</body></html>".encode(),  # 200 OK, но это не лента
    ],
    ids=["broken", "plain-text", "empty", "entity-bomb", "html-page"],
)
def test_bad_content_raises_feed_parse_error(content):
    with pytest.raises(FeedParseError):
        parse_feed(content, SOURCE, NOW)


def test_only_newest_items_per_feed_are_kept():
    entries = "".join(
        f"<item><title>n{i}</title><link>https://news.test/{i}</link>"
        f"<pubDate>{format_datetime(NOW - timedelta(minutes=i))}</pubDate></item>"
        for i in range(MAX_ITEMS_PER_FEED + 10)
    )
    xml = f'<rss version="2.0"><channel>{entries}</channel></rss>'.encode()
    items = parse_feed(xml, SOURCE, NOW)
    assert len(items) == MAX_ITEMS_PER_FEED
    assert items[0].title == "n0"
    assert items[-1].title == f"n{MAX_ITEMS_PER_FEED - 1}"


def test_long_title_is_truncated():
    xml = (
        f"<rss><channel><item><title>{'я' * 1000}</title><link>https://news.test/1</link>"
        f"<pubDate>{format_datetime(NOW)}</pubDate></item></channel></rss>"
    ).encode()
    (item,) = parse_feed(xml, SOURCE, NOW)
    assert len(item.title) == MAX_TITLE_LENGTH and item.title.endswith("…")


@pytest.mark.parametrize(
    "a,b",
    [
        ("https://a.test/x", "HTTPS://A.TEST:443/x/#comments"),
        ("https://a.test/x?a=1&b=2", "https://a.test/x?b=2&a=1&utm_source=rss&utm_campaign=z"),
        ("http://a.test/x", "http://a.test:80/x?fbclid=abc"),
        ("https://a.test", "https://a.test/"),
    ],
)
def test_equivalent_urls_get_the_same_hash(a, b):
    assert url_hash(a) == url_hash(b)


def test_different_urls_get_different_hashes():
    assert url_hash("https://a.test/x") != url_hash("https://a.test/y")
    assert url_hash("https://a.test/x?id=1") != url_hash("https://a.test/x?id=2")
    assert url_hash("http://a.test/x") != url_hash("https://a.test/x")
    assert len(url_hash("https://a.test/x")) == 64


def test_normalize_url_drops_tracking_and_fragment():
    assert normalize_url("HTTPS://News.Test:443/a/1/?b=2&utm_source=x&a=1#frag") == "https://news.test/a/1?a=1&b=2"


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://news.test/a?b=1", True),
        ("http://news.test/", True),
        ("HTTPS://NEWS.TEST/x", True),
        ("javascript:alert(1)", False),
        ("data:text/html,<script>1</script>", False),
        ("ftp://news.test/file", False),
        ("//news.test/x", False),
        ("/relative/path", False),
        ("https://user:pass@news.test/", False),
        ("https://news.test:99999/", False),
        ("https://news.test/a b", False),
        ("https://news.test/\nx", False),
        ("https://", False),
        ("", False),
        (None, False),
    ],
)
def test_is_safe_url(url, expected):
    assert is_safe_url(url) is expected