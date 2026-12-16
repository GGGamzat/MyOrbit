from datetime import datetime, timedelta

import httpx
import pytest

from app.config import settings
from app.news_sources import MAX_FEED_BYTES, SOURCES
from app.news_weights import DEFAULT_PARAMS


def source_for(category: str):
    """Первая лента категории: тесты не привязаны к конкретным id, список лент можно менять."""
    return next(s for s in SOURCES if s.category == category)


def by_id(sources: list[dict]) -> dict[str, dict]:
    return {s["id"]: s for s in sources}


async def test_news_requires_profile_and_does_not_touch_network(client, feed_server):
    r = await client.get("/api/news")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "profile_not_found"
    assert feed_server.calls == []


async def test_news_are_ranked_with_reasons_and_breakdown(client, make_profile, serve_feed, news_now):
    tech, sport = source_for("technology"), source_for("sport")
    serve_feed(tech, ("fast", 30), ("slow", 300))
    serve_feed(sport, ("match", 10))
    await make_profile(interests=["technology"])

    r = await client.get("/api/news")
    assert r.status_code == 200
    body = r.json()
    assert [i["title"] for i in body["items"]] == [f"{tech.id}:fast", f"{tech.id}:slow", f"{sport.id}:match"]

    first = body["items"][0]
    assert first["rank"] == 1 and first["category"] == "technology" and first["category_title"] == "Технологии"
    assert first["source_id"] == tech.id and first["source_title"] == tech.title
    assert len(first["id"]) == 64
    assert first["reasons"][0] == "Совпадает с вашим интересом «Технологии»"
    assert [f["id"] for f in first["breakdown"]] == ["interest", "recency", "diversity"]
    assert first["score"] == pytest.approx(sum(f["contribution"] for f in first["breakdown"]))

    assert body["profile_snapshot"]["interests"] == ["technology"]
    assert body["profile_snapshot"]["mode"] == "personalized"
    assert body["stale"] is False
    assert datetime.fromisoformat(body["fetched_at"]) == news_now
    assert [s["id"] for s in body["sources"]] == [s.id for s in SOURCES]
    statuses = by_id(body["sources"])
    assert statuses[tech.id]["status"] == statuses[sport.id]["status"] == "ok"
    assert statuses[source_for("science").id]["status"] == "error"  # лента не настроена в mock-сети


async def test_failed_feeds_do_not_break_the_others(client, make_profile, serve_feed, feed_server):
    tech, science, sport = source_for("technology"), source_for("science"), source_for("sport")
    serve_feed(tech, ("a", 20))
    feed_server.fail(science.url, httpx.ReadTimeout("slow"))
    feed_server.serve(sport.url, b"oops", status=500)
    await make_profile()

    r = await client.get("/api/news")
    assert r.status_code == 200
    body = r.json()
    assert [i["source_id"] for i in body["items"]] == [tech.id]
    statuses = by_id(body["sources"])
    assert statuses[tech.id]["status"] == "ok" and statuses[tech.id]["error"] is None
    assert statuses[science.id]["status"] == "error" and "время ожидания" in statuses[science.id]["error"]
    assert statuses[science.id]["last_success_at"] is None
    assert statuses[sport.id]["error"] == "HTTP 500"
    assert body["stale"] is False


@pytest.mark.parametrize(
    "content,status,expected",
    [
        (b"<rss><channel><item>", 200, "XML"),
        (b"<html><body>captcha</body></html>", 200, "не похож"),
        (b"x" * (MAX_FEED_BYTES + 1), 200, "слишком большой"),
        (b"", 503, "HTTP 503"),
    ],
    ids=["broken-xml", "html-page", "too-large", "http-503"],
)
async def test_bad_feed_responses_become_source_errors(
    client, make_profile, serve_feed, feed_server, content, status, expected
):
    tech, sport = source_for("technology"), source_for("sport")
    feed_server.serve(tech.url, content, status=status)
    serve_feed(sport, ("ok", 5))  # одна рабочая лента, чтобы ответ был 200 и в нём были видны статусы
    await make_profile()

    body = (await client.get("/api/news")).json()
    status_tech = by_id(body["sources"])[tech.id]
    assert status_tech["status"] == "error" and expected in status_tech["error"]
    assert [i["source_id"] for i in body["items"]] == [sport.id]


async def test_all_sources_down_and_empty_cache_returns_503_without_hammering(
    client, make_profile, feed_server
):
    await make_profile(interests=["sport"])
    r = await client.get("/api/news")
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "news_unavailable"
    assert len(feed_server.calls) == len(SOURCES)

    again = await client.get("/api/news")  # TTL ещё не истёк: упавшие ленты не опрашиваются заново
    assert again.status_code == 503
    assert len(feed_server.calls) == len(SOURCES)


async def test_all_sources_down_but_cache_exists_returns_stale_cache(
    client, make_profile, serve_feed, feed_server, set_now, news_now
):
    tech = source_for("technology")
    serve_feed(tech, ("cached", 60))
    await make_profile()
    assert (await client.get("/api/news")).json()["stale"] is False

    feed_server.fail_all()
    set_now(news_now + timedelta(minutes=settings.news_ttl_minutes + 1))
    r = await client.get("/api/news")
    assert r.status_code == 200
    body = r.json()
    assert body["stale"] is True
    assert [i["title"] for i in body["items"]] == [f"{tech.id}:cached"]
    assert all(s["status"] == "error" for s in body["sources"])
    assert datetime.fromisoformat(by_id(body["sources"])[tech.id]["last_success_at"]) == news_now


async def test_cache_ttl_controls_network_requests(
    client, make_profile, serve_feed, feed_server, set_now, news_now
):
    serve_feed(source_for("technology"), ("a", 10))
    await make_profile()
    ttl = timedelta(minutes=settings.news_ttl_minutes)

    await client.get("/api/news")
    assert len(feed_server.calls) == len(SOURCES)
    await client.get("/api/news")
    assert len(feed_server.calls) == len(SOURCES)  # кэш свежий: сети нет

    set_now(news_now + ttl - timedelta(minutes=1))
    await client.get("/api/news")
    assert len(feed_server.calls) == len(SOURCES)

    set_now(news_now + ttl + timedelta(minutes=1))
    await client.get("/api/news")
    assert len(feed_server.calls) == 2 * len(SOURCES)  # TTL истёк: обновление


async def test_refresh_has_a_cooldown(client, make_profile, serve_feed, feed_server, set_now, news_now):
    serve_feed(source_for("technology"), ("a", 10))
    await make_profile()
    await client.get("/api/news")
    calls = len(feed_server.calls)

    r = await client.post("/api/news/refresh")
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "refresh_too_soon"
    assert len(feed_server.calls) == calls

    set_now(news_now + timedelta(seconds=61))
    r = await client.post("/api/news/refresh")
    assert r.status_code == 200
    assert len(r.json()["items"]) == 1
    assert len(feed_server.calls) == 2 * calls  # принудительное обновление идёт мимо TTL


async def test_changing_interests_reorders_news_without_new_requests(
    client, make_profile, serve_feed, feed_server
):
    tech, sport = source_for("technology"), source_for("sport")
    serve_feed(tech, ("t", 180))
    serve_feed(sport, ("s", 60))
    await make_profile(interests=["technology"])

    first = (await client.get("/api/news")).json()
    assert [i["category"] for i in first["items"]] == ["technology", "sport"]
    calls = len(feed_server.calls)

    r = await client.put("/api/profile", json={"birth_date": "2000-05-15", "interests": ["sport"]})
    assert r.status_code == 200
    second = (await client.get("/api/news")).json()
    assert [i["category"] for i in second["items"]] == ["sport", "technology"]
    assert second["profile_snapshot"]["interests"] == ["sport"]
    assert second["items"][0]["reasons"][0] == "Совпадает с вашим интересом «Спорт»"
    assert len(feed_server.calls) == calls  # порядок считается на лету, кэш не трогали


async def test_without_interests_feed_is_chronological(client, make_profile, serve_feed):
    serve_feed(source_for("technology"), ("old", 60))
    serve_feed(source_for("sport"), ("new", 10))
    await make_profile(interests=[])

    body = (await client.get("/api/news")).json()
    assert [i["category"] for i in body["items"]] == ["sport", "technology"]
    assert body["profile_snapshot"]["mode"] == "chronological"
    assert body["items"][0]["reasons"][0].startswith("Интересы не выбраны")
    assert [f["id"] for f in body["items"][0]["breakdown"]] == ["recency"]


async def test_limit_and_category_filter(client, make_profile, serve_feed):
    serve_feed(source_for("technology"), ("a", 10), ("b", 20), ("c", 30))
    serve_feed(source_for("sport"), ("d", 15))
    await make_profile(interests=["technology"])

    assert len((await client.get("/api/news", params={"limit": 2})).json()["items"]) == 2
    only_sport = (await client.get("/api/news", params={"category": "sport"})).json()["items"]
    assert [i["category"] for i in only_sport] == ["sport"]
    assert only_sport[0]["rank"] == 1


@pytest.mark.parametrize(
    "params,code,field",
    [
        ({"limit": 0}, "validation_error", "limit"),
        ({"limit": 51}, "validation_error", "limit"),
        ({"limit": "abc"}, "validation_error", "limit"),
        ({"category": "astrology"}, "unknown_category", "category"),
    ],
)
async def test_query_validation(client, make_profile, feed_server, params, code, field):
    await make_profile()
    r = await client.get("/api/news", params=params)
    assert r.status_code == 422
    err = r.json()["error"]
    assert (err["code"], err["field"]) == (code, field)
    assert feed_server.calls == []


async def test_same_article_in_two_feeds_is_listed_once(client, make_profile, feed_server, make_rss, news_now):
    first, second = SOURCES[0], SOURCES[1]
    shared = make_rss([("Общая новость", "https://news.test/shared", news_now - timedelta(minutes=5))])
    feed_server.serve(first.url, shared)
    feed_server.serve(second.url, shared)
    await make_profile()

    body = (await client.get("/api/news")).json()
    assert [(i["title"], i["source_id"]) for i in body["items"]] == [("Общая новость", first.id)]


async def test_unsafe_and_incomplete_entries_never_reach_the_api(client, make_profile, feed_server, fixture_bytes):
    feed_server.serve(source_for("technology").url, fixture_bytes("rss_sample.xml"))
    await make_profile()

    items = (await client.get("/api/news")).json()["items"]
    assert len(items) == 3
    assert all(i["url"].startswith(("http://", "https://")) for i in items)


async def test_items_older_than_retention_are_not_shown(client, make_profile, serve_feed):
    tech = source_for("technology")
    serve_feed(tech, ("ancient", 8 * 24 * 60))
    await make_profile()

    r = await client.get("/api/news")
    assert r.status_code == 200  # лента ответила, просто свежих записей нет: это пустое состояние, а не ошибка
    body = r.json()
    assert body["items"] == []
    assert by_id(body["sources"])[tech.id]["status"] == "ok"


async def test_ranking_info_describes_factors_and_weights(client):
    r = await client.get("/api/news/ranking")
    assert r.status_code == 200
    body = r.json()
    assert {f["id"]: f["weight"] for f in body["factors"]} == {
        "interest": DEFAULT_PARAMS.interest_weight,
        "recency": DEFAULT_PARAMS.recency_weight,
        "diversity": -DEFAULT_PARAMS.diversity_penalty,
        "feedback": DEFAULT_PARAMS.feedback_weight,  # этап 5: фактор ваших отметок
    }
    assert [f["id"] for f in body["factors"]] == ["interest", "recency", "diversity", "feedback"]
    feedback = next(f for f in body["factors"] if f["id"] == "feedback")
    assert "clamp" in feedback["formula"] and "ничего не скрывает" in feedback["description"]
    assert body["parameters"]["recency_half_life_hours"] == DEFAULT_PARAMS.recency_half_life_hours
    assert body["parameters"]["feedback_clamp"] == DEFAULT_PARAMS.feedback_clamp
    assert {"feedback_category_step", "feedback_source_step", "feedback_half_life_days"} <= set(body["parameters"])
    assert body["tie_break"] and body["notes"]