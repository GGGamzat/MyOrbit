"""Чистые правила пересчёта весов адаптации. Без БД, сети, часов и случайности: «сейчас» приходит параметром.

Модель: вклад отметки = знак × шаг (категории или источника), затем он затухает экспоненциально.
Вес ключа = сумма вкладов всех действующих отметок. Хранится линейная сумма (raw), предел применяется при чтении.
Так как затухание умножает ВСЕ вклады на один и тот же множитель, сумму можно хранить «приведённой» к моменту
последнего изменения и затухать лениво, без потерь точности.
"""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.adaptation import DEFAULT_ADAPTATION, AdaptationParams

SIGNS: dict[str, int] = {"interesting": 1, "not_interesting": -1}


@dataclass(frozen=True, slots=True)
class WeightState:
    raw: float                # сумма вкладов, приведённая к updated_at, без предела
    interesting: int          # число действующих отметок «интересно»
    not_interesting: int
    updated_at: datetime


def decay_factor(age: timedelta, half_life_days: float) -> float:
    """Множитель затухания: 1 для свежего вклада, 0.5 через период полураспада. Будущее считается «сейчас»."""
    days = max(age.total_seconds(), 0.0) / 86400
    return math.pow(0.5, days / half_life_days)


def step_for(kind: str, params: AdaptationParams = DEFAULT_ADAPTATION) -> float:
    return params.category_step if kind == "category" else params.source_step


def limit_for(kind: str, params: AdaptationParams = DEFAULT_ADAPTATION) -> float:
    return params.category_max if kind == "category" else params.source_max


def contribution(kind: str, value: str, params: AdaptationParams = DEFAULT_ADAPTATION) -> float:
    """Вклад свежей отметки: +шаг для «интересно», −шаг для «не интересно»."""
    return SIGNS[value] * step_for(kind, params)


def apply_change(
    state: WeightState | None,
    now: datetime,
    kind: str,
    *,
    remove: tuple[str, datetime] | None = None,
    add: str | None = None,
    params: AdaptationParams = DEFAULT_ADAPTATION,
) -> WeightState:
    """Новое состояние веса после снятия старой отметки (remove = (значение, когда поставлена)) и/или
    добавления новой (add = значение). Замена отметки = remove + add в одном вызове.

    Снятие вычитает вклад ровно в том размере, который он имеет сейчас (с учётом затухания), поэтому
    поставить и снять отметку = вернуть вес к исходному. Без отметок вес равен нулю точно (без накопленной погрешности).
    """
    base = state if state is not None else WeightState(0.0, 0, 0, now)
    raw = base.raw * decay_factor(now - base.updated_at, params.half_life_days)
    interesting, not_interesting = base.interesting, base.not_interesting

    if remove is not None:
        value, marked_at = remove
        raw -= contribution(kind, value, params) * decay_factor(now - marked_at, params.half_life_days)
        if value == "interesting":
            interesting = max(interesting - 1, 0)
        else:
            not_interesting = max(not_interesting - 1, 0)
    if add is not None:
        raw += contribution(kind, add, params)
        if add == "interesting":
            interesting += 1
        else:
            not_interesting += 1
    if interesting + not_interesting == 0:
        raw = 0.0
    return WeightState(raw, interesting, not_interesting, now)


def decayed_raw(state: WeightState, now: datetime, params: AdaptationParams = DEFAULT_ADAPTATION) -> float:
    return state.raw * decay_factor(now - state.updated_at, params.half_life_days)


def effective_weight(
    state: WeightState, now: datetime, kind: str, params: AdaptationParams = DEFAULT_ADAPTATION
) -> float:
    """Вес, который реально участвует в подборе: затухание, предел, округление, отсечение шума."""
    limit = limit_for(kind, params)
    value = max(-limit, min(limit, decayed_raw(state, now, params)))
    value = round(value, 4) + 0.0  # «+ 0.0» превращает -0.0 в 0.0
    return 0.0 if abs(value) < params.min_effective_weight else value


def is_at_limit(
    state: WeightState, now: datetime, kind: str, params: AdaptationParams = DEFAULT_ADAPTATION
) -> bool:
    """Вес упёрт в предел: дополнительные отметки в ту же сторону уже ничего не меняют."""
    return abs(decayed_raw(state, now, params)) >= limit_for(kind, params) - 1e-9