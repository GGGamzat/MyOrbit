from datetime import date

import pytest


def by_day(body: dict) -> dict[int, dict]:
    return {d["day"]: d for d in body["days"]}


async def test_month_structure_and_today_flag(client):
    r = await client.get("/api/calendar/2026/12")
    assert r.status_code == 200
    body = r.json()
    assert (body["year"], body["month"]) == (2026, 12)
    assert [d["date"] for d in body["days"]] == [f"2026-12-{n:02d}" for n in range(1, 32)]
    days = by_day(body)
    assert [n for n, d in days.items() if d["is_today"]] == [12]
    assert days[13]["is_future"] is True
    assert days[12]["is_future"] is False
    assert body["birthday"] is None  # профиля нет
    assert all(d["percent"] is None and d["habits_total"] == 0 for d in body["days"])


async def test_percent_per_day(client, set_today, make_habit, check):
    set_today(date(2026, 12, 1))
    a = await make_habit("А")
    b = await make_habit("Б")
    set_today(date(2026, 12, 10))
    c = await make_habit("В")
    set_today(date(2026, 12, 12))

    await check(a["id"], "2026-12-05", True)
    await check(b["id"], "2026-12-05", True)
    await check(a["id"], "2026-12-06", True)
    await check(c["id"], "2026-12-10", True)

    days = by_day((await client.get("/api/calendar/2026/12")).json())
    assert (days[5]["habits_done"], days[5]["habits_total"], days[5]["percent"]) == (2, 2, 100)
    assert (days[6]["habits_done"], days[6]["habits_total"], days[6]["percent"]) == (1, 2, 50)
    assert (days[4]["habits_done"], days[4]["habits_total"], days[4]["percent"]) == (0, 2, 0)
    # «В» создана 10 числа: в знаменатель попадает только с этого дня
    assert (days[10]["habits_done"], days[10]["habits_total"], days[10]["percent"]) == (1, 3, 33)
    assert (days[12]["habits_done"], days[12]["habits_total"], days[12]["percent"]) == (0, 3, 0)
    # будущее: процента нет
    assert days[13]["percent"] is None
    assert days[13]["habits_done"] == 0


async def test_archived_habits_are_excluded(client, set_today, make_habit, check):
    set_today(date(2026, 12, 1))
    a = await make_habit("А")
    b = await make_habit("Б")
    set_today(date(2026, 12, 12))
    await check(a["id"], "2026-12-05", True)
    await check(b["id"], "2026-12-05", True)

    await client.delete(f"/api/habits/{b['id']}")
    d5 = by_day((await client.get("/api/calendar/2026/12")).json())[5]
    assert (d5["habits_done"], d5["habits_total"], d5["percent"]) == (1, 1, 100)


@pytest.mark.parametrize(
    "year,month,days_count",
    [(2028, 2, 29), (2027, 2, 28), (2000, 2, 29), (2100, 2, 28), (2026, 4, 30), (2026, 1, 31)],
)
async def test_days_in_month_including_leap_years(client, year, month, days_count):
    body = (await client.get(f"/api/calendar/{year}/{month}")).json()
    assert len(body["days"]) == days_count
    assert body["days"][-1]["date"] == f"{year}-{month:02d}-{days_count:02d}"


async def test_birthday_marked_in_its_day(client):
    await client.put("/api/profile", json={"birth_date": "1990-12-12", "interests": []})
    body = (await client.get("/api/calendar/2026/12")).json()
    assert body["birthday"] == "2026-12-12"
    d = by_day(body)[12]
    assert d["is_birthday"] is True
    assert d["is_today"] is True
    assert sum(1 for x in body["days"] if x["is_birthday"]) == 1

    other = (await client.get("/api/calendar/2026/11")).json()
    assert other["birthday"] is None
    assert not any(x["is_birthday"] for x in other["days"])


async def test_feb_29_birthday(client):
    await client.put("/api/profile", json={"birth_date": "2000-02-29", "interests": []})

    leap = (await client.get("/api/calendar/2028/2")).json()
    assert leap["birthday"] == "2028-02-29"
    assert by_day(leap)[29]["is_birthday"] is True

    non_leap_feb = (await client.get("/api/calendar/2027/2")).json()
    assert non_leap_feb["birthday"] is None
    assert not any(d["is_birthday"] for d in non_leap_feb["days"])

    non_leap_mar = (await client.get("/api/calendar/2027/3")).json()
    assert non_leap_mar["birthday"] == "2027-03-01"
    assert by_day(non_leap_mar)[1]["is_birthday"] is True


@pytest.mark.parametrize("path,field", [("2026/13", "month"), ("2026/0", "month"), ("1899/5", "year"), ("2101/5", "year")])
async def test_calendar_path_validation(client, path, field):
    r = await client.get(f"/api/calendar/{path}")
    assert r.status_code == 422
    err = r.json()["error"]
    assert (err["code"], err["field"]) == ("validation_error", field)