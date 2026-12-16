from datetime import timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.adaptation import DEFAULT_ADAPTATION
from app.models import NewsAdaptationWeight, NewsFeedback
from app.news_sources import SOURCES
from app.services import adaptation as adaptation_service

P = DEFAULT_ADAPTATION
MINUS = "\u2212"  # так _signed рисует минус в reasons


def source_for(category: str):
    return next(s for s in SOURCES if s.category == category)


def slugs(body: dict) -> list[str]:
    return [i["title"].split(":", 1)[1] for i in body["items"]]


def ids(body: dict) -> dict[str, str]:
    return {i["title"].split(":", 1)[1]: i["id"] for i in body["items"]}


def item(body: dict, slug: str) -> dict:
    return next(i for i in body["items"] if i["title"].endswith(f":{slug}"))


async def get_news(client, **params) -> dict:
    r = await client.get("/api/news", params=params)
    assert r.status_code == 200, r.text
    return r.json()


async def mark(client, news_id: str, value: str):
    return await client.put(f"/api/news/{news_id}/feedback", json={"value": value})


async def adaptation(client) -> dict:
    r = await client.get("/api/news/adaptation")
    assert r.status_code == 200, r.text
    return r.json()


def weights(body: dict, group: str) -> dict[str, float]:
    return {w["id"]: w["weight"] for w in body[group]}


@pytest.fixture
def prepare(client, make_profile, serve_feed):
    """Две близкие по баллу новости: «t1» (технологии, 30 мин) чуть впереди «s1» (спорт, 40 мин).
    Обе категории в интересах, поэтому порядок решают свежесть и отметки."""

    async def _prepare(tech=(("t1", 30),), sport=(("s1", 40),), interests=("technology", "sport")):
        serve_feed(source_for("technology"), *tech)
        serve_feed(source_for("sport"), *sport)
        await make_profile(interests=list(interests))
        return await get_news(client)

    return _prepare


# ---------- Постановка, замена, снятие ----------


async def test_baseline_has_no_adaptation(client, prepare):
    body = await prepare()
    assert slugs(body) == ["t1", "s1"]
    assert body["adaptation"]["applied"] is False and body["adaptation"]["marks_total"] == 0
    assert all(i["feedback"] is None and i["position_without_adaptation"] == i["rank"] for i in body["items"])
    assert all("feedback" not in [f["id"] for f in i["breakdown"]] for i in body["items"])


async def test_not_interesting_demotes_and_explains(client, prepare):
    base = await prepare()
    r = await mark(client, ids(base)["t1"], "not_interesting")
    assert r.status_code == 200
    out = r.json()
    assert (out["value"], out["category"], out["category_title"]) == ("not_interesting", "technology", "Технологии")
    assert out["source_id"] == source_for("technology").id and out["title"].endswith(":t1")

    body = await get_news(client)
    assert slugs(body) == ["s1", "t1"]
    t1 = item(body, "t1")
    shift = P.category_step + P.source_step
    feedback = next(f for f in t1["breakdown"] if f["id"] == "feedback")
    assert feedback["value"] == pytest.approx(-shift) and feedback["weight"] == 1.0
    assert feedback["contribution"] == pytest.approx(-shift)
    assert f"Учтены ваши отметки ({MINUS}0.25)" in t1["reasons"]
    assert t1["score"] == pytest.approx(sum(f["contribution"] for f in t1["breakdown"]))
    assert t1["feedback"] == "not_interesting" and item(body, "s1")["feedback"] is None
    # какие данные повлияли на порядок
    assert (t1["rank"], t1["position_without_adaptation"]) == (2, 1)
    assert (item(body, "s1")["rank"], item(body, "s1")["position_without_adaptation"]) == (1, 2)
    ad = body["adaptation"]
    assert (ad["applied"], ad["marks_total"], ad["marks_not_interesting"], ad["items_moved"]) == (True, 1, 1, 2)
    assert ad["active_weights"] == 2  # категория и источник


async def test_interesting_promotes(client, prepare):
    base = await prepare()
    assert (await mark(client, ids(base)["s1"], "interesting")).status_code == 200
    body = await get_news(client)
    assert slugs(body) == ["s1", "t1"]
    assert f"Учтены ваши отметки (+0.25)" in item(body, "s1")["reasons"]


async def test_replacing_a_mark_replaces_its_effect(client, prepare):
    base = await prepare()
    news_id = ids(base)["t1"]
    await mark(client, news_id, "not_interesting")
    await mark(client, news_id, "interesting")  # замена, а не вторая отметка

    ad = await adaptation(client)
    assert (ad["marks_total"], ad["marks_interesting"], ad["marks_not_interesting"]) == (1, 1, 0)
    assert weights(ad, "categories") == {"technology": pytest.approx(P.category_step)}
    assert weights(ad, "sources") == {source_for("technology").id: pytest.approx(P.source_step)}
    assert slugs(await get_news(client)) == ["t1", "s1"]


async def test_same_mark_twice_does_not_stack_or_refresh(client, prepare, set_now, news_now):
    base = await prepare()
    news_id = ids(base)["t1"]
    first = (await mark(client, news_id, "interesting")).json()
    set_now(news_now + timedelta(days=3))
    second = (await mark(client, news_id, "interesting")).json()

    assert second["marked_at"] == first["marked_at"]  # время не «освежилось», затухание не сбросилось
    ad = await adaptation(client)
    assert ad["marks_total"] == 1
    assert weights(ad, "categories")["technology"] < P.category_step  # три дня затухания, второй PUT ничего не добавил


async def test_removing_a_mark_restores_the_baseline(client, prepare):
    base = await prepare()
    news_id = ids(base)["t1"]
    await mark(client, news_id, "not_interesting")
    assert slugs(await get_news(client)) == ["s1", "t1"]

    assert (await client.delete(f"/api/news/{news_id}/feedback")).status_code == 204
    assert await get_news(client) == base
    ad = await adaptation(client)
    assert ad["applied"] is False and ad["categories"] == [] and ad["sources"] == [] and ad["marks_total"] == 0

    assert (await client.delete(f"/api/news/{news_id}/feedback")).status_code == 204  # повтор: идемпотентно
    assert (await client.delete(f"/api/news/{'0' * 64}/feedback")).status_code == 204  # отметки не было вовсе


# ---------- Границы, затухание ----------


async def test_weights_are_bounded_and_nothing_is_hidden(client, prepare):
    tech = tuple((f"t{i}", 30 + i) for i in range(6))
    base = await prepare(tech=tech, sport=(("s1", 40),), interests=("technology",))
    for slug, news_id in ids(base).items():
        if slug.startswith("t"):
            assert (await mark(client, news_id, "not_interesting")).status_code == 200

    ad = await adaptation(client)
    category = ad["categories"][0]
    assert category["weight"] == -P.category_max and category["at_limit"] is True
    assert weights(ad, "sources")[source_for("technology").id] == -P.source_max
    assert category["not_interesting_count"] == 6

    body = await get_news(client)
    assert len(body["items"]) == 7  # «не интересно» не скрывает новости
    t0 = item(body, "t0")
    assert next(f for f in t0["breakdown"] if f["id"] == "feedback")["value"] == -1.0  # потолок фактора
    # и без фильтрации по limit новость доступна через категорию
    only_tech = await get_news(client, category="technology")
    assert len(only_tech["items"]) == 6


async def test_unmarking_from_saturation_is_exact(client, prepare):
    tech = tuple((f"t{i}", 30 + i) for i in range(6))
    base = await prepare(tech=tech, sport=(("s1", 40),), interests=("technology",))
    tech_ids = [i for slug, i in ids(base).items() if slug.startswith("t")]
    for news_id in tech_ids:
        await mark(client, news_id, "not_interesting")
    for news_id in tech_ids[:3]:
        await client.delete(f"/api/news/{news_id}/feedback")

    ad = await adaptation(client)
    assert weights(ad, "categories")["technology"] == pytest.approx(-3 * P.category_step)  # −0.45, не «залипло» на −0.6
    assert ad["categories"][0]["at_limit"] is False


async def test_marks_fade_with_time(client, prepare, set_now, news_now):
    base = await prepare()
    await mark(client, ids(base)["t1"], "interesting")

    set_now(news_now + timedelta(days=P.half_life_days))
    ad = await adaptation(client)
    assert weights(ad, "categories")["technology"] == pytest.approx(P.category_step / 2, abs=1e-4)
    assert ad["applied"] is True

    set_now(news_now + timedelta(days=600))
    ad = await adaptation(client)
    assert ad["applied"] is False and ad["marks_total"] == 1  # отметка есть, влияния уже нет
    assert weights(ad, "categories") == {"technology": 0.0}


# ---------- Просмотр, сравнение, сохранение ----------


async def test_adaptation_view_lists_titles_rules_and_recent_marks(client, prepare, set_now, news_now):
    base = await prepare(tech=(("t1", 30), ("t2", 90)))
    await mark(client, ids(base)["t1"], "not_interesting")
    set_now(news_now + timedelta(minutes=5))
    await mark(client, ids(base)["s1"], "interesting")

    ad = await adaptation(client)
    assert {c["id"]: c["title"] for c in ad["categories"]} == {"technology": "Технологии", "sport": "Спорт"}
    assert {s["id"]: s["title"] for s in ad["sources"]} == {
        source_for("technology").id: source_for("technology").title,
        source_for("sport").id: source_for("sport").title,
    }
    assert [r["title"].split(":", 1)[1] for r in ad["recent_feedback"]] == ["s1", "t1"]  # новые первыми
    assert ad["recent_feedback"][0]["value"] == "interesting"
    rules = ad["rules"]
    assert (rules["category_step"], rules["source_step"]) == (P.category_step, P.source_step)
    assert (rules["category_max"], rules["source_max"], rules["half_life_days"]) == (
        P.category_max, P.source_max, P.half_life_days
    )
    assert ad["notes"] and ad["as_of"]


async def test_position_without_adaptation_is_known_beyond_the_limit(client, prepare):
    base = await prepare()
    await mark(client, ids(base)["t1"], "not_interesting")
    body = await get_news(client, limit=1)
    assert slugs(body) == ["s1"]
    assert body["items"][0]["position_without_adaptation"] == 2  # прежнее место известно, хотя t1 не показана


async def test_refresh_also_applies_adaptation(client, prepare, set_now, news_now):
    base = await prepare()
    await mark(client, ids(base)["t1"], "not_interesting")
    set_now(news_now + timedelta(seconds=61))
    r = await client.post("/api/news/refresh")
    assert r.status_code == 200
    body = r.json()
    assert body["adaptation"]["applied"] is True and body["adaptation"]["marks_total"] == 1


async def test_results_are_deterministic(client, prepare):
    base = await prepare()
    await mark(client, ids(base)["t1"], "not_interesting")
    assert await get_news(client) == await get_news(client)
    assert await adaptation(client) == await adaptation(client)


async def test_state_survives_a_restart(client, prepare, engine, news_now):
    base = await prepare()
    await mark(client, ids(base)["t1"], "not_interesting")

    # «Перезапуск»: новая сессия БД, никакого общего состояния процесса
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as fresh:
        snapshot = await adaptation_service.load_snapshot(fresh, news_now)
        assert snapshot.adjustments["categories"] == {"technology": pytest.approx(-P.category_step)}
        assert snapshot.adjustments["sources"] == {source_for("technology").id: pytest.approx(-P.source_step)}
        assert (snapshot.marks_total, snapshot.marks_not_interesting) == (1, 1)
    assert slugs(await get_news(client)) == ["s1", "t1"]


# ---------- Сброс ----------


async def test_reset_returns_the_stage_4_order_and_is_idempotent(client, prepare, engine):
    base = await prepare()
    news_ids = ids(base)
    await mark(client, news_ids["t1"], "not_interesting")
    await mark(client, news_ids["s1"], "interesting")
    assert (await get_news(client))["adaptation"]["applied"] is True

    r = await client.delete("/api/news/adaptation")
    assert r.status_code == 200
    assert r.json()["removed_marks"] == 2 and r.json()["removed_weights"] == 4  # 2 категории + 2 источника

    assert await get_news(client) == base  # подборка этапа 4: порядок, баллы, разбивка, пояснения
    ad = await adaptation(client)
    assert (ad["applied"], ad["marks_total"], ad["categories"], ad["sources"], ad["recent_feedback"]) == (
        False, 0, [], [], []
    )
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as s:
        assert await s.scalar(select(func.count()).select_from(NewsFeedback)) == 0
        assert await s.scalar(select(func.count()).select_from(NewsAdaptationWeight)) == 0

    again = (await client.delete("/api/news/adaptation")).json()
    assert (again["removed_marks"], again["removed_weights"]) == (0, 0)  # повторный сброс безопасен

    await mark(client, news_ids["t1"], "not_interesting")  # после сброса адаптация снова работает
    assert slugs(await get_news(client)) == ["s1", "t1"]


# ---------- Интересы вместе с адаптацией ----------


async def test_changing_interests_keeps_adaptation(client, prepare):
    base = await prepare()
    await mark(client, ids(base)["t1"], "not_interesting")
    before = await adaptation(client)

    r = await client.put("/api/profile", json={"birth_date": "2000-05-15", "interests": ["sport"]})
    assert r.status_code == 200
    body = await get_news(client)
    assert slugs(body) == ["s1", "t1"]
    t1 = item(body, "t1")
    assert "feedback" in [f["id"] for f in t1["breakdown"]]  # отметки на месте
    assert next(f for f in t1["breakdown"] if f["id"] == "interest")["value"] == 0.0  # интересы пересчитаны
    assert body["profile_snapshot"]["interests"] == ["sport"] and body["adaptation"]["marks_total"] == 1
    after = await adaptation(client)
    assert (after["categories"], after["sources"], after["marks_total"]) == (
        before["categories"], before["sources"], before["marks_total"]
    )


# ---------- Валидация и новость не из кэша ----------


@pytest.mark.parametrize(
    "bad_id",
    ["abc", "A" * 64, "g" * 64, "a" * 63, "a" * 65],
    ids=["short", "uppercase", "not-hex", "63-chars", "65-chars"],
)
async def test_invalid_news_id_is_422(client, bad_id):
    for response in (
        await client.put(f"/api/news/{bad_id}/feedback", json={"value": "interesting"}),
        await client.delete(f"/api/news/{bad_id}/feedback"),
    ):
        assert response.status_code == 422
        err = response.json()["error"]
        assert (err["code"], err["field"]) == ("validation_error", "news_id")


@pytest.mark.parametrize(
    "payload,code,field",
    [
        ({"value": "love"}, "validation_error", "value"),
        ({"value": 1}, "validation_error", "value"),
        ({}, "field_required", "value"),
        ({"value": "interesting", "extra": 1}, "unknown_field", "extra"),
    ],
)
async def test_invalid_feedback_body(client, prepare, payload, code, field):
    base = await prepare()
    r = await client.put(f"/api/news/{ids(base)['t1']}/feedback", json=payload)
    assert r.status_code == 422
    assert (r.json()["error"]["code"], r.json()["error"]["field"]) == (code, field)
    assert (await adaptation(client))["marks_total"] == 0


async def test_marking_an_unknown_news_is_404_and_changes_nothing(client, prepare):
    await prepare()
    r = await mark(client, "0" * 64, "interesting")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "news_not_found"
    ad = await adaptation(client)
    assert (ad["marks_total"], ad["categories"], ad["sources"]) == (0, [], [])


async def test_existing_mark_can_be_changed_after_the_news_left_the_cache(client, prepare, set_now, news_now):
    base = await prepare(tech=(("t1", 30), ("t2", 60)))
    news_ids = ids(base)
    await mark(client, news_ids["t1"], "interesting")

    set_now(news_now + timedelta(days=8))  # обе новости старше 7 дней: из выдачи ушли
    assert (await mark(client, news_ids["t2"], "interesting")).status_code == 404  # новую отметку не поставить
    r = await mark(client, news_ids["t1"], "not_interesting")  # а старую можно изменить по снимку
    assert r.status_code == 200 and r.json()["category"] == "technology"

    ad = await adaptation(client)
    assert (ad["marks_interesting"], ad["marks_not_interesting"]) == (0, 1)
    assert weights(ad, "categories")["technology"] == pytest.approx(-P.category_step)  # старый вклад снят полностью
    assert (await client.delete(f"/api/news/{news_ids['t1']}/feedback")).status_code == 204
    assert (await adaptation(client))["categories"] == []