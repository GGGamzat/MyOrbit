from datetime import date, timedelta

import pytest

TODAY = date(2026, 12, 12)


async def test_requires_profile(client):
    r = await client.get("/api/horoscope/2026-12-12")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "profile_not_found"


async def test_response_shape_and_entertainment_flag(client, make_profile):
    await make_profile("2000-05-15")  # Телец
    r = await client.get("/api/horoscope/2026-12-12")
    assert r.status_code == 200
    body = r.json()
    assert body["is_entertainment"] is True
    assert body["disclaimer"]
    assert body["date"] == "2026-12-12"
    assert body["sign"] == {"id": "taurus", "name": "Телец", "symbol": "♉"}
    assert body["general"].startswith("Телец")
    assert [a["id"] for a in body["areas"]] == ["work", "relationships", "health"]
    assert [a["title"] for a in body["areas"]] == ["Работа", "Отношения", "Самочувствие"]
    assert all(a["text"] for a in body["areas"])
    assert 1 <= body["lucky_number"] <= 9
    assert body["intention"]


async def test_same_request_gives_same_result(client, make_profile):
    await make_profile()
    first = (await client.get("/api/horoscope/2026-12-12")).json()
    second = (await client.get("/api/horoscope/2026-12-12")).json()
    assert first == second


async def test_other_date_or_other_sign_changes_result(client, make_profile):
    await make_profile("2000-05-15")
    today = (await client.get("/api/horoscope/2026-12-12")).json()
    tomorrow = (await client.get("/api/horoscope/2026-12-13")).json()
    assert (today["general"], today["lucky_number"]) != (tomorrow["general"], tomorrow["lucky_number"]) or (
        today["areas"] != tomorrow["areas"]
    )

    await make_profile("2000-04-01")  # Овен
    aries = (await client.get("/api/horoscope/2026-12-12")).json()
    assert aries["sign"]["id"] == "aries"
    assert aries["general"].startswith("Овен")
    assert aries != today


async def test_date_range_boundaries(client, make_profile):
    await make_profile()
    low = (TODAY - timedelta(days=365)).isoformat()
    high = (TODAY + timedelta(days=365)).isoformat()
    assert (await client.get(f"/api/horoscope/{low}")).status_code == 200
    assert (await client.get(f"/api/horoscope/{high}")).status_code == 200

    for bad in ((TODAY - timedelta(days=366)).isoformat(), (TODAY + timedelta(days=366)).isoformat()):
        r = await client.get(f"/api/horoscope/{bad}")
        assert r.status_code == 422
        err = r.json()["error"]
        assert (err["code"], err["field"]) == ("date_out_of_range", "date")


@pytest.mark.parametrize("bad", ["12.12.2026", "2026-2-3", "20261212", "2026-02-30", "abc"])
async def test_invalid_date_format(client, make_profile, bad):
    await make_profile()
    r = await client.get(f"/api/horoscope/{bad}")
    assert r.status_code == 422
    err = r.json()["error"]
    assert (err["code"], err["field"]) == ("invalid_date_format", "date")


async def test_date_is_checked_before_profile(client):
    # Профиля нет, но дата вне диапазона: клиент сначала узнаёт о своей ошибке
    r = await client.get("/api/horoscope/2030-01-01")
    assert r.json()["error"]["code"] == "date_out_of_range"