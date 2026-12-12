import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

ALLOWED = [4, 6, 8, 10, 12, 20]


async def test_history_is_empty_before_first_roll(client):
    r = await client.get("/api/dice")
    assert r.status_code == 200
    body = r.json()
    assert body["rolls"] == []
    assert body["limit"] == 20
    assert body["allowed_sides"] == ALLOWED
    assert body["is_entertainment"] is True and body["disclaimer"]


async def test_roll_without_body_defaults_to_d6(client, seq_rng):
    rng = seq_rng(4, 2)
    r = await client.post("/api/dice/roll")
    assert r.status_code == 201
    body = r.json()
    assert (body["sides"], body["result"]) == (6, 4)
    assert body["id"] and body["created_at"]
    assert body["is_entertainment"] is True and body["disclaimer"]

    empty_object = await client.post("/api/dice/roll", json={})
    assert (empty_object.json()["sides"], empty_object.json()["result"]) == (6, 2)
    assert rng.calls == [("randint", 1, 6), ("randint", 1, 6)]


@pytest.mark.parametrize("sides", ALLOWED)
async def test_every_allowed_die_asks_rng_for_1_to_sides(client, seq_rng, sides):
    rng = seq_rng(sides)  # максимальная грань
    r = await client.post("/api/dice/roll", json={"sides": sides})
    assert r.status_code == 201
    assert (r.json()["sides"], r.json()["result"]) == (sides, sides)
    assert rng.calls == [("randint", 1, sides)]


@pytest.mark.parametrize("bad", [3, 0, -6, 7, 100, "6", True, None, 6.5, [6]])
async def test_invalid_sides(client, bad):
    r = await client.post("/api/dice/roll", json={"sides": bad})
    assert r.status_code == 422
    err = r.json()["error"]
    assert (err["code"], err["field"]) == ("invalid_sides", "sides")
    assert (await client.get("/api/dice")).json()["rolls"] == []  # неудачный бросок не сохраняется


async def test_unknown_field_is_rejected(client):
    r = await client.post("/api/dice/roll", json={"sides": 6, "cheat": 6})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "unknown_field"


async def test_real_rng_stays_in_range(client):
    for _ in range(60):
        body = (await client.post("/api/dice/roll", json={"sides": 20})).json()
        assert 1 <= body["result"] <= 20


async def test_history_is_newest_first_and_limited_to_20(client, seq_rng, engine):
    results = [(i % 20) + 1 for i in range(25)]
    seq_rng(*results)
    ids = []
    for _ in results:
        ids.append((await client.post("/api/dice/roll", json={"sides": 20})).json()["id"])

    body = (await client.get("/api/dice")).json()
    assert len(body["rolls"]) == 20
    assert [r["result"] for r in body["rolls"]] == results[::-1][:20]
    assert [r["id"] for r in body["rolls"]] == ids[::-1][:20]
    # Лимит действует только на выдачу: в БД сохранены все 25 бросков
    async with engine.connect() as conn:
        assert await conn.scalar(text("SELECT count(*) FROM dice_rolls")) == 25


async def test_rolls_do_not_depend_on_each_other(client, seq_rng):
    seq_rng(1, 1, 1)  # одинаковые результаты подряд: каждый бросок всё равно новая запись
    for _ in range(3):
        assert (await client.post("/api/dice/roll", json={"sides": 6})).status_code == 201
    assert len((await client.get("/api/dice")).json()["rolls"]) == 3


async def test_database_rejects_result_outside_sides(engine):
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(text("INSERT INTO dice_rolls (sides, result) VALUES (6, 7)"))
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(text("INSERT INTO dice_rolls (sides, result) VALUES (6, 0)"))