from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

COMPLETION_WINDOW_DAYS = 30

# Правила (все функции чистые, «сегодня» приходит параметром):
# 1. Отметки в будущем игнорируются.
# 2. Сегодняшний день, пока он не отмечен, не считается пропуском: «день ещё не закончился».
#    Поэтому серия не обрывается, если вчера выполнено, а сегодня отметки пока нет.
# 3. Текущая серия: подряд идущие выполненные дни, заканчивающиеся сегодня (если сегодня отмечено)
#    или вчера (если сегодня не отмечено). Если не отмечены ни сегодня, ни вчера, серия равна 0.
# 4. Процент за 30 дней: окно = последние 30 дней, включая сегодня, но не раньше start_date.
#    Неотмеченный сегодняшний день в знаменатель не входит (то же правило 2).


@dataclass(frozen=True, slots=True)
class Completion:
    done: int
    total: int
    percent: int


@dataclass(frozen=True, slots=True)
class HabitStats:
    current_streak: int
    best_streak: int
    completion: Completion


def percent_of(done: int, total: int) -> int:
    """Целый процент с округлением половины вверх (round() в Python округляет к чётному)."""
    if total <= 0:
        return 0
    return (done * 100 + total // 2) // total


def _up_to(done_dates: Iterable[date], today: date) -> set[date]:
    return {d for d in done_dates if d <= today}


def current_streak(done_dates: Iterable[date], today: date) -> int:
    done = _up_to(done_dates, today)
    anchor = today if today in done else today - timedelta(days=1)
    streak = 0
    while anchor in done:
        streak += 1
        anchor -= timedelta(days=1)
    return streak


def best_streak(done_dates: Iterable[date], today: date) -> int:
    best = run = 0
    prev: date | None = None
    for day in sorted(_up_to(done_dates, today)):
        run = run + 1 if prev is not None and (day - prev).days == 1 else 1
        best = max(best, run)
        prev = day
    return best


def completion(
    done_dates: Iterable[date], start_date: date, today: date, window_days: int = COMPLETION_WINDOW_DAYS
) -> Completion:
    done = _up_to(done_dates, today)
    window_start = max(today - timedelta(days=window_days - 1), start_date)
    window_end = today if today in done else today - timedelta(days=1)
    if window_end < window_start:  # привычка создана сегодня и ещё не отмечена
        return Completion(done=0, total=0, percent=0)
    total = (window_end - window_start).days + 1
    done_count = sum(1 for d in done if window_start <= d <= window_end)
    return Completion(done=done_count, total=total, percent=percent_of(done_count, total))


def compute_stats(done_dates: Iterable[date], start_date: date, today: date) -> HabitStats:
    dates = set(done_dates)
    return HabitStats(
        current_streak=current_streak(dates, today),
        best_streak=best_streak(dates, today),
        completion=completion(dates, start_date, today),
    )