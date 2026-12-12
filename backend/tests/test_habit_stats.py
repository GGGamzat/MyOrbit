from datetime import date, timedelta

import pytest

from app.services.habit_stats import (
    best_streak,
    completion,
    compute_stats,
    current_streak,
    percent_of,
)

TODAY = date(2026, 12, 12)
LONG_AGO = date(2020, 1, 1)


def days(*offsets: int) -> set[date]:
    """Смещения в днях относительно TODAY: 0 = сегодня, -1 = вчера."""
    return {TODAY + timedelta(days=o) for o in offsets}


# ---------- current_streak ----------


def test_streak_empty():
    assert current_streak(set(), TODAY) == 0


def test_streak_only_today():
    assert current_streak(days(0), TODAY) == 1


def test_streak_only_yesterday_today_not_done_yet():
    assert current_streak(days(-1), TODAY) == 1


def test_streak_not_broken_by_unchecked_today():
    assert current_streak(days(-1, -2), TODAY) == 2


def test_streak_broken_when_yesterday_missed_but_today_done():
    assert current_streak(days(0, -2, -3), TODAY) == 1


def test_streak_zero_when_today_and_yesterday_missed():
    assert current_streak(days(-2, -3, -4), TODAY) == 0


def test_streak_counts_run_ending_today():
    assert current_streak(days(0, -1, -2, -3), TODAY) == 4


def test_streak_stops_at_gap():
    assert current_streak(days(0, -1, -3, -4, -5), TODAY) == 2


def test_streak_ignores_future_dates():
    assert current_streak(days(1, 2), TODAY) == 0
    assert current_streak(days(0, 1), TODAY) == 1


def test_streak_across_year_boundary():
    today = date(2027, 1, 2)
    done = {date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 2)}
    assert current_streak(done, today) == 3


# ---------- best_streak ----------


def test_best_streak_empty():
    assert best_streak(set(), TODAY) == 0


def test_best_streak_picks_longest_run():
    assert best_streak(days(0, -1, -3, -4, -5), TODAY) == 3


def test_best_streak_single_days():
    assert best_streak(days(-2, -5, -9), TODAY) == 1


def test_best_streak_ignores_future():
    assert best_streak(days(1, 2, 3), TODAY) == 0


def test_best_streak_across_leap_day():
    done = {date(2028, 2, 28), date(2028, 2, 29), date(2028, 3, 1)}
    assert best_streak(done, date(2028, 3, 5)) == 3


def test_best_streak_not_less_than_current():
    done = days(0, -1, -2)
    assert best_streak(done, TODAY) >= current_streak(done, TODAY)


# ---------- completion ----------


@pytest.mark.parametrize(
    "done,total,expected",
    [(0, 0, 0), (0, 5, 0), (1, 2, 50), (1, 3, 33), (2, 3, 67), (1, 8, 13), (5, 5, 100)],
)
def test_percent_of_rounds_half_up(done, total, expected):
    assert percent_of(done, total) == expected


def test_completion_new_habit_not_done_yet():
    c = completion(set(), TODAY, TODAY)
    assert (c.done, c.total, c.percent) == (0, 0, 0)


def test_completion_new_habit_done_today():
    c = completion(days(0), TODAY, TODAY)
    assert (c.done, c.total, c.percent) == (1, 1, 100)


def test_completion_today_not_in_denominator_until_done():
    start = TODAY - timedelta(days=2)
    c = completion({start}, start, TODAY)  # окно: позавчера и вчера
    assert (c.done, c.total, c.percent) == (1, 2, 50)


def test_completion_full_window_is_30_days_when_today_done():
    c = completion(days(*range(-29, 1)), LONG_AGO, TODAY)
    assert (c.done, c.total, c.percent) == (30, 30, 100)


def test_completion_window_is_29_days_when_today_not_done():
    c = completion(days(*range(-29, 0)), LONG_AGO, TODAY)
    assert (c.done, c.total, c.percent) == (29, 29, 100)


def test_completion_clamped_by_start_date():
    c = completion(set(), TODAY - timedelta(days=4), TODAY)
    assert (c.done, c.total) == (0, 4)


def test_completion_ignores_checks_outside_window():
    c = completion(days(-40), LONG_AGO, TODAY)
    assert (c.done, c.total, c.percent) == (0, 29, 0)


def test_compute_stats_combines_all():
    s = compute_stats(days(-1, -2, -4), TODAY - timedelta(days=10), TODAY)
    assert s.current_streak == 2
    assert s.best_streak == 2
    assert s.completion.total == 10  # 10 дней до вчера включительно (сегодня не отмечено)
    assert s.completion.done == 3