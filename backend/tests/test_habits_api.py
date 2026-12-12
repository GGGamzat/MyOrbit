from datetime import date

import pytest
from sqlalchemy import text

TODAY = "2026-12-12"


# ---------- Создание и валидация ----------


async def test_create_habit(client):
    r = await client.post("/api/habits", json={"title": "  Пить   воду ", "emoji": "💧", "color": "#3B82F6"})
    assert r.status_code == 201
    body = r.json()
    assert body["title"] == "Пить воду"
    assert body["emoji"] == "💧"
    assert body["color"] == "#3b82f6"
    assert body["start_date"] == TODAY
    assert body["stats"] == {
        "current_streak": 0,
        "best_streak": 0,
        "completion_30d": {"done": 0, "total": 0, "percent": 0},
    }


async def test_list_returns_only_active_in_creation_order(client, make_habit):
    a = await make_habit("Бег")
    b = await make_habit("Чтение")
    await client.delete(f"/api/habits/{a['id']}")
    c = await make_habit("Йога")
    r = await client.get("/api/habits")
    assert [h["id"] for h in r.json()] == [b["id"], c["id"]]


@pytest.mark.parametrize(
    "payload,code,field",
    [
        ({"title": ""}, "invalid_title", "title"),
        ({"title": "   "}, "invalid_title", "title"),
        ({"title": "x" * 61}, "invalid_title", "title"),
        ({"title": 123}, "invalid_title", "title"),
        ({}, "field_required", "title"),
        ({"title": "Бег", "color": "red"}, "invalid_color", "color"),
        ({"title": "Бег", "emoji": "x" * 17}, "invalid_emoji", "emoji"),
        ({"title": "Бег", "foo": 1}, "unknown_field", "foo"),
    ],
)
async def test_create_validation_errors(client, payload, code, field):
    r = await client.post("/api/habits", json=payload)
    assert r.status_code == 422
    err = r.json()["error"]
    assert (err["code"], err["field"]) == (code, field)


async def test_title_exactly_60_chars_is_ok(client):
    r = await client.post("/api/habits", json={"title": "я" * 60})
    assert r.status_code == 201


# ---------- Дубли и лимит ----------


async def test_duplicate_title_case_insensitive(client, make_habit):
    await make_habit("Пить воду")
    r = await client.post("/api/habits", json={"title": "  пить ВОДУ "})
    assert r.status_code == 409
    err = r.json()["error"]
    assert (err["code"], err["field"]) == ("duplicate_habit_title", "title")


async def test_title_can_be_reused_after_archive(client, make_habit):
    h = await make_habit("Бег")
    await client.delete(f"/api/habits/{h['id']}")
    r = await client.post("/api/habits", json={"title": "Бег"})
    assert r.status_code == 201


async def test_active_habit_limit(client, make_habit):
    created = [await make_habit(f"Привычка {i}") for i in range(20)]
    r = await client.post("/api/habits", json={"title": "Лишняя"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "habit_limit_reached"

    await client.delete(f"/api/habits/{created[0]['id']}")  # архивная в лимит не входит
    r = await client.post("/api/habits", json={"title": "Лишняя"})
    assert r.status_code == 201


# ---------- Переименование ----------


async def test_rename_habit(client, make_habit):
    h = await make_habit("Бег")
    r = await client.patch(f"/api/habits/{h['id']}", json={"title": "Утренний бег"})
    assert r.status_code == 200
    assert r.json()["title"] == "Утренний бег"
    assert (await client.get("/api/habits")).json()[0]["title"] == "Утренний бег"


async def test_rename_to_other_case_of_own_title_is_ok(client, make_habit):
    h = await make_habit("бег")
    r = await client.patch(f"/api/habits/{h['id']}", json={"title": "Бег"})
    assert r.status_code == 200


async def test_rename_to_existing_title_conflicts(client, make_habit):
    await make_habit("Бег")
    other = await make_habit("Чтение")
    r = await client.patch(f"/api/habits/{other['id']}", json={"title": "бег"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "duplicate_habit_title"


async def test_patch_emoji_null_clears_it(client, make_habit):
    h = await make_habit("Бег", emoji="🏃")
    r = await client.patch(f"/api/habits/{h['id']}", json={"emoji": None})
    assert r.status_code == 200
    assert r.json()["emoji"] is None
    assert r.json()["title"] == "Бег"


async def test_patch_empty_body_and_null_title(client, make_habit):
    h = await make_habit("Бег")
    r = await client.patch(f"/api/habits/{h['id']}", json={})
    assert (r.status_code, r.json()["error"]["code"]) == (422, "empty_patch")
    r = await client.patch(f"/api/habits/{h['id']}", json={"title": None})
    assert (r.status_code, r.json()["error"]["code"]) == (422, "invalid_title")


async def test_patch_unknown_habit(client):
    r = await client.patch("/api/habits/999", json={"title": "X"})
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "habit_not_found"


# ---------- Отметки ----------


async def test_check_is_idempotent(client, make_habit, check):
    h = await make_habit()
    for _ in range(3):
        r = await check(h["id"], TODAY, True)
        assert r.status_code == 200
        assert r.json() == {"habit_id": h["id"], "date": TODAY, "done": True}

    history = (await client.get(f"/api/habits/{h['id']}/history?from={TODAY}&to={TODAY}")).json()
    assert history["checks"] == [TODAY]  # дубля нет

    for _ in range(2):  # повторное снятие тоже не падает
        r = await check(h["id"], TODAY, False)
        assert r.status_code == 200
        assert r.json()["done"] is False
    history = (await client.get(f"/api/habits/{h['id']}/history?from={TODAY}&to={TODAY}")).json()
    assert history["checks"] == []


async def test_cannot_check_future_day(client, make_habit, check):
    h = await make_habit()
    for done in (True, False):
        r = await check(h["id"], "2026-12-13", done)
        assert r.status_code == 422
        err = r.json()["error"]
        assert (err["code"], err["field"]) == ("check_date_in_future", "date")


async def test_cannot_check_day_before_habit_start(client, make_habit, check):
    h = await make_habit()  # start_date = 2026-12-12
    r = await check(h["id"], "2026-12-11", True)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "check_date_before_start"


@pytest.mark.parametrize("bad", ["2026-13-01", "2026-02-30", "12.12.2026", "20261212", "abc"])
async def test_check_invalid_date_format(client, make_habit, check, bad):
    h = await make_habit()
    r = await check(h["id"], bad, True)
    assert r.status_code == 422
    err = r.json()["error"]
    assert (err["code"], err["field"]) == ("invalid_date_format", "date")


async def test_check_body_validation(client, make_habit):
    h = await make_habit()
    url = f"/api/habits/{h['id']}/checks/{TODAY}"
    r = await client.put(url, json={"done": "yes"})
    assert r.status_code == 422
    assert r.json()["error"]["field"] == "done"
    r = await client.put(url, json={})
    assert r.json()["error"]["code"] == "field_required"


async def test_check_unknown_habit(client, check):
    r = await check(999, TODAY, True)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "habit_not_found"


# ---------- Отметки по дням ----------


async def test_day_view_shows_marks_of_selected_day(client, set_today, make_habit, check):
    set_today(date(2026, 12, 10))
    h = await make_habit("Бег")
    set_today(date(2026, 12, 12))
    assert (await check(h["id"], "2026-12-10", True)).status_code == 200

    d10 = (await client.get("/api/habits/day/2026-12-10")).json()
    assert d10["habits"][0]["done"] is True
    assert d10["habits"][0]["can_check"] is True

    d11 = (await client.get("/api/habits/day/2026-12-11")).json()
    assert d11["habits"][0]["done"] is False

    d12 = (await client.get(f"/api/habits/day/{TODAY}")).json()
    assert d12["is_today"] is True
    assert d12["habits"][0]["done"] is False


async def test_day_view_before_habit_start_and_future(client, set_today, make_habit):
    set_today(date(2026, 12, 10))
    await make_habit("Бег")
    set_today(date(2026, 12, 12))

    before = (await client.get("/api/habits/day/2026-12-09")).json()
    assert before["habits"] == []  # в тот день привычки ещё не было

    future = (await client.get("/api/habits/day/2026-12-13")).json()
    assert future["is_future"] is True
    assert future["habits"][0]["can_check"] is False
    assert future["habits"][0]["done"] is False


async def test_day_view_excludes_archived_and_validates_date(client, make_habit):
    h = await make_habit("Бег")
    await client.delete(f"/api/habits/{h['id']}")
    assert (await client.get(f"/api/habits/day/{TODAY}")).json()["habits"] == []

    r = await client.get("/api/habits/day/not-a-date")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_date_format"


# ---------- Архивация и история ----------


async def test_archive_keeps_history(client, set_today, make_habit, check):
    set_today(date(2026, 12, 10))
    h = await make_habit("Бег")
    set_today(date(2026, 12, 12))
    await check(h["id"], "2026-12-10", True)
    await check(h["id"], "2026-12-11", True)

    r = await client.delete(f"/api/habits/{h['id']}")
    assert r.status_code == 204
    assert r.content == b""

    assert (await client.get("/api/habits")).json() == []

    history = (await client.get(f"/api/habits/{h['id']}/history?from=2026-12-01&to=2026-12-31")).json()
    assert history["archived"] is True
    assert history["checks"] == ["2026-12-10", "2026-12-11"]


async def test_archived_habit_is_read_only(client, make_habit, check):
    h = await make_habit()
    await client.delete(f"/api/habits/{h['id']}")
    assert (await client.delete(f"/api/habits/{h['id']}")).status_code == 404
    assert (await client.patch(f"/api/habits/{h['id']}", json={"title": "X"})).status_code == 404
    assert (await check(h["id"], TODAY, True)).status_code == 404


async def test_deleting_habit_row_cascades_checks(client, engine, make_habit, check):
    h = await make_habit()
    assert (await check(h["id"], TODAY, True)).status_code == 200
    async with engine.begin() as conn:
        await conn.execute(text("DELETE FROM habits WHERE id = :id"), {"id": h["id"]})
        count = await conn.scalar(text("SELECT count(*) FROM habit_checks"))
    assert count == 0


async def test_history_is_sorted_and_limited_to_range(client, set_today, make_habit, check):
    set_today(date(2026, 12, 1))
    h = await make_habit()
    set_today(date(2026, 12, 12))
    for day in ("2026-12-05", "2026-12-03", "2026-12-09"):
        await check(h["id"], day, True)
    r = await client.get(f"/api/habits/{h['id']}/history?from=2026-12-03&to=2026-12-08")
    assert r.json()["checks"] == ["2026-12-03", "2026-12-05"]
    assert r.json()["from_date"] == "2026-12-03"


async def test_history_range_limits(client, make_habit):
    h = await make_habit()
    base = f"/api/habits/{h['id']}/history"

    ok = await client.get(f"{base}?from=2025-12-12&to=2026-12-12")  # ровно 366 дней
    assert ok.status_code == 200

    too_large = await client.get(f"{base}?from=2025-12-11&to=2026-12-12")  # 367 дней
    assert too_large.status_code == 422
    assert too_large.json()["error"]["code"] == "range_too_large"

    reversed_range = await client.get(f"{base}?from=2026-12-12&to=2026-12-01")
    assert reversed_range.json()["error"]["code"] == "invalid_range"

    bad_format = await client.get(f"{base}?from=12.12.2026&to=2026-12-12")
    err = bad_format.json()["error"]
    assert (err["code"], err["field"]) == ("invalid_date_format", "from")

    missing = await client.get(f"{base}?to=2026-12-12")
    err = missing.json()["error"]
    assert (err["code"], err["field"]) == ("field_required", "from")


async def test_history_unknown_habit(client):
    r = await client.get("/api/habits/999/history?from=2026-12-01&to=2026-12-02")
    assert r.status_code == 404


# ---------- Статистика через API ----------


async def test_stats_via_api(client, set_today, make_habit, check):
    set_today(date(2026, 12, 1))
    h = await make_habit()
    set_today(date(2026, 12, 12))
    for day in ("2026-12-01", "2026-12-02", "2026-12-03", "2026-12-05"):
        await check(h["id"], day, True)

    stats = (await client.get("/api/habits")).json()[0]["stats"]
    # сегодня и вчера не отмечены, серия оборвана; окно 12-01..12-11: 4 из 11
    assert stats["current_streak"] == 0
    assert stats["best_streak"] == 3
    assert stats["completion_30d"] == {"done": 4, "total": 11, "percent": 36}

    await check(h["id"], "2026-12-11", True)
    await check(h["id"], "2026-12-12", True)
    stats = (await client.get("/api/habits")).json()[0]["stats"]
    assert stats["current_streak"] == 2
    assert stats["best_streak"] == 3
    assert stats["completion_30d"] == {"done": 6, "total": 12, "percent": 50}


async def test_streak_survives_unchecked_today(client, set_today, make_habit, check):
    set_today(date(2026, 12, 10))
    h = await make_habit()
    set_today(date(2026, 12, 12))
    await check(h["id"], "2026-12-10", True)
    await check(h["id"], "2026-12-11", True)
    stats = (await client.get("/api/habits")).json()[0]["stats"]
    assert stats["current_streak"] == 2  # сегодня ещё не отмечено, но серия жива