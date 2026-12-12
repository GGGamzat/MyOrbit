import pytest


async def test_health(client):
    r = await client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok"}


async def test_interests_catalog(client):
    r = await client.get("/api/interests")
    assert r.status_code == 200
    ids = [i["id"] for i in r.json()]
    assert ids == ["technology", "science", "economy", "sport", "culture", "health", "world", "politics"]
    assert all(i["title"] for i in r.json())


async def test_profile_not_found(client):
    r = await client.get("/api/profile")
    assert r.status_code == 404
    err = r.json()["error"]
    assert err["code"] == "profile_not_found"
    assert err["message"]


async def test_create_profile(client):
    r = await client.put(
        "/api/profile", json={"birth_date": "2000-05-15", "interests": ["technology", "science"]}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["birth_date"] == "2000-05-15"
    assert body["interests"] == ["technology", "science"]
    assert body["age"] == 26  # «сегодня» в тестах = 2026-12-12
    assert body["zodiac"]["id"] == "taurus"
    assert body["zodiac"]["symbol"] == "♉"
    assert body["birthday"]["next_date"] == "2027-05-15"
    assert body["birthday"]["is_today"] is False


async def test_get_after_create(client):
    await client.put("/api/profile", json={"birth_date": "1990-12-12", "interests": ["sport"]})
    r = await client.get("/api/profile")
    assert r.status_code == 200
    body = r.json()
    assert body["age"] == 36
    assert body["birthday"]["is_today"] is True
    assert body["zodiac"]["id"] == "sagittarius"


async def test_update_profile_keeps_single_record(client):
    first = (await client.put("/api/profile", json={"birth_date": "2000-05-15", "interests": ["sport"]})).json()
    second = (
        await client.put("/api/profile", json={"birth_date": "1995-01-01", "interests": ["culture", "world"]})
    ).json()

    assert second["birth_date"] == "1995-01-01"
    assert second["interests"] == ["culture", "world"]
    assert second["zodiac"]["id"] == "capricorn"
    assert second["created_at"] == first["created_at"]  # запись обновилась, а не создалась заново

    got = (await client.get("/api/profile")).json()
    assert got["birth_date"] == "1995-01-01"


async def test_empty_interests_allowed(client):
    r = await client.put("/api/profile", json={"birth_date": "2000-05-15"})
    assert r.status_code == 200
    assert r.json()["interests"] == []


@pytest.mark.parametrize(
    "payload,code,field",
    [
        ({"birth_date": "2027-01-01", "interests": []}, "birth_date_in_future", "birth_date"),
        ({"birth_date": "1900-01-01", "interests": []}, "birth_date_too_old", "birth_date"),
        ({"birth_date": "15.05.2000", "interests": []}, "invalid_birth_date_format", "birth_date"),
        ({"birth_date": "2000-02-30", "interests": []}, "invalid_birth_date_format", "birth_date"),
        ({"birth_date": "20000515", "interests": []}, "invalid_birth_date_format", "birth_date"),
        ({"birth_date": "2000-05-15", "interests": ["astrology"]}, "unknown_interest", "interests"),
        ({"birth_date": "2000-05-15", "interests": ["sport", "sport"]}, "duplicate_interests", "interests"),
        ({"birth_date": "2000-05-15", "interests": ["sport"] * 9}, "too_many_interests", "interests"),
        ({"interests": []}, "field_required", "birth_date"),
        ({"birth_date": "2000-05-15", "foo": 1}, "unknown_field", "foo"),
    ],
)
async def test_validation_errors_have_unified_format(client, payload, code, field):
    r = await client.put("/api/profile", json=payload)
    assert r.status_code == 422
    err = r.json()["error"]
    assert (err["code"], err["field"]) == (code, field)
    assert err["message"]


async def test_invalid_json_body(client):
    r = await client.put("/api/profile", content="{not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_json"


async def test_unknown_route_uses_unified_format(client):
    r = await client.get("/api/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"