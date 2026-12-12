import asyncio
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.tarot import TAROT_DECK

TODAY = date(2026, 12, 12)
TODAY_S = TODAY.isoformat()
YESTERDAY_S = (TODAY - timedelta(days=1)).isoformat()
TOMORROW_S = (TODAY + timedelta(days=1)).isoformat()


# ---------- Колода ----------


def test_deck_has_22_unique_cards():
    assert len(TAROT_DECK) == 22
    assert [c.id for c in TAROT_DECK] == list(range(22))
    assert len({c.name for c in TAROT_DECK}) == 22
    assert all(c.name and c.meaning for c in TAROT_DECK)


# ---------- GET ----------


async def test_get_before_draw_returns_null_card(client):
    r = await client.get(f"/api/tarot/{TODAY_S}")
    assert r.status_code == 200
    body = r.json()
    assert body["card"] is None
    assert body["drawn_at"] is None
    assert body["can_draw"] is True
    assert body["is_entertainment"] is True
    assert body["disclaimer"]


async def test_get_future_day_is_empty_and_not_drawable(client):
    body = (await client.get(f"/api/tarot/{TOMORROW_S}")).json()
    assert body["card"] is None
    assert body["can_draw"] is False


@pytest.mark.parametrize("bad", ["12.12.2026", "2026-02-30", "x"])
async def test_invalid_date_format(client, bad):
    for method in (client.get, client.post):
        url = f"/api/tarot/{bad}" if method is client.get else f"/api/tarot/{bad}/draw"
        r = await method(url)
        assert r.status_code == 422
        err = r.json()["error"]
        assert (err["code"], err["field"]) == ("invalid_date_format", "date")


# ---------- POST ----------


async def test_draw_uses_injected_rng_and_is_visible_via_get(client, seq_rng):
    rng = seq_rng(5)
    r = await client.post(f"/api/tarot/{TODAY_S}/draw")
    assert r.status_code == 201
    body = r.json()
    assert body["card"]["id"] == 5
    assert body["card"]["name"] == "Иерофант"
    assert body["already_drawn"] is False
    assert body["is_entertainment"] is True and body["disclaimer"]
    assert rng.calls == [("randrange", 22)]

    got = (await client.get(f"/api/tarot/{TODAY_S}")).json()
    assert got["card"]["id"] == 5
    assert got["drawn_at"] == body["drawn_at"]
    assert got["can_draw"] is False


async def test_last_card_of_deck_is_reachable(client, seq_rng):
    seq_rng(21)
    r = await client.post(f"/api/tarot/{TODAY_S}/draw")
    assert r.json()["card"]["name"] == "Мир"


async def test_repeat_draw_returns_same_card_without_new_random(client, seq_rng):
    rng = seq_rng(5)  # одно значение: второй вызов rng уронил бы тест
    first = await client.post(f"/api/tarot/{TODAY_S}/draw")
    second = await client.post(f"/api/tarot/{TODAY_S}/draw")
    third = await client.post(f"/api/tarot/{TODAY_S}/draw")

    assert (first.status_code, second.status_code, third.status_code) == (201, 200, 200)
    assert [first.json()["already_drawn"], second.json()["already_drawn"], third.json()["already_drawn"]] == [
        False, True, True,
    ]
    assert second.json()["card"] == first.json()["card"] == third.json()["card"]
    assert second.json()["drawn_at"] == first.json()["drawn_at"]
    assert len(rng.calls) == 1


async def test_different_days_are_independent(client, seq_rng):
    seq_rng(3, 7)
    today = (await client.post(f"/api/tarot/{TODAY_S}/draw")).json()
    yesterday = (await client.post(f"/api/tarot/{YESTERDAY_S}/draw")).json()
    assert (today["card"]["id"], yesterday["card"]["id"]) == (3, 7)
    assert (await client.get(f"/api/tarot/{TODAY_S}")).json()["card"]["id"] == 3
    assert (await client.get(f"/api/tarot/{YESTERDAY_S}")).json()["card"]["id"] == 7


async def test_future_day_cannot_be_drawn(client, seq_rng, engine):
    rng = seq_rng()  # пустой: rng не должен вызываться
    r = await client.post(f"/api/tarot/{TOMORROW_S}/draw")
    assert r.status_code == 422
    err = r.json()["error"]
    assert (err["code"], err["field"]) == ("draw_date_in_future", "date")
    assert rng.calls == []
    assert (await client.get(f"/api/tarot/{TOMORROW_S}")).json()["card"] is None
    async with engine.connect() as conn:
        assert await conn.scalar(text("SELECT count(*) FROM tarot_draws")) == 0


async def test_concurrent_draws_create_exactly_one_card(client, engine):
    responses = await asyncio.gather(*(client.post(f"/api/tarot/{TODAY_S}/draw") for _ in range(8)))
    bodies = [r.json() for r in responses]

    assert sorted(r.status_code for r in responses) == [200] * 7 + [201]
    assert sum(1 for b in bodies if b["already_drawn"] is False) == 1
    assert len({b["card"]["id"] for b in bodies}) == 1
    async with engine.connect() as conn:
        assert await conn.scalar(text("SELECT count(*) FROM tarot_draws")) == 1