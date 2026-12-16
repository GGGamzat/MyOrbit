"""Чистая логика адаптации: без БД, сети и часов."""

from datetime import datetime, timedelta, timezone

import pytest

from app.adaptation import DEFAULT_ADAPTATION
from app.news_weights import DEFAULT_PARAMS
from app.services.adaptation_rules import (
    WeightState,
    apply_change,
    contribution,
    decay_factor,
    effective_weight,
    is_at_limit,
)
from app.services.news_ranking import NewsCandidate, rank_news

T0 = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
P = DEFAULT_ADAPTATION
HALF = timedelta(days=P.half_life_days)


def add(state, kind, value, now=T0):
    return apply_change(state, now, kind, add=value)


def test_steps_and_signs_differ_for_category_and_source():
    assert contribution("category", "interesting") == P.category_step
    assert contribution("category", "not_interesting") == -P.category_step
    assert contribution("source", "interesting") == P.source_step
    assert contribution("source", "not_interesting") == -P.source_step
    assert P.category_step > P.source_step


def test_limits_match_the_ranking_clamp():
    # Сумма пределов не превышает потолок фактора feedback: ограничение не «обрезает» веса молча
    assert P.category_max + P.source_max == pytest.approx(DEFAULT_PARAMS.feedback_clamp)


def test_decay_halves_every_half_life():
    assert decay_factor(timedelta(0), P.half_life_days) == 1.0
    assert decay_factor(HALF, P.half_life_days) == pytest.approx(0.5)
    assert decay_factor(2 * HALF, P.half_life_days) == pytest.approx(0.25)
    assert decay_factor(timedelta(days=-3), P.half_life_days) == 1.0  # будущее считается «сейчас»


def test_marks_accumulate_with_counters():
    state = None
    for _ in range(2):
        state = add(state, "category", "interesting")
    state = add(state, "category", "not_interesting")
    assert (state.interesting, state.not_interesting) == (2, 1)
    assert state.raw == pytest.approx(P.category_step)  # +2 −1


def test_effective_weight_is_clamped_but_raw_is_not():
    state = None
    for _ in range(6):
        state = add(state, "category", "interesting")
    assert state.raw == pytest.approx(6 * P.category_step)  # 0.9 > предела
    assert effective_weight(state, T0, "category") == P.category_max
    assert is_at_limit(state, T0, "category")

    negative = None
    for _ in range(10):
        negative = add(negative, "source", "not_interesting")
    assert effective_weight(negative, T0, "source") == -P.source_max  # граница и с отрицательной стороны


def test_removal_after_saturation_is_exact():
    state = None
    for _ in range(6):
        state = add(state, "category", "interesting")
    for _ in range(3):
        state = apply_change(state, T0, "category", remove=("interesting", T0))
    # Три оставшиеся отметки: 0.45, а не «0.6 минус три шага»
    assert effective_weight(state, T0, "category") == pytest.approx(3 * P.category_step)
    assert not is_at_limit(state, T0, "category")


def test_removing_every_mark_returns_exactly_zero():
    state = None
    for _ in range(7):
        state = add(state, "source", "not_interesting")
    for _ in range(7):
        state = apply_change(state, T0, "source", remove=("not_interesting", T0))
    assert (state.raw, state.interesting, state.not_interesting) == (0.0, 0, 0)  # без накопленной погрешности


def test_replacing_a_mark_equals_removing_and_adding():
    marked = add(None, "category", "interesting")
    later = T0 + timedelta(days=10)
    replaced = apply_change(marked, later, "category", remove=("interesting", T0), add="not_interesting")
    two_steps = apply_change(
        apply_change(marked, later, "category", remove=("interesting", T0)), later, "category", add="not_interesting"
    )
    assert replaced.raw == pytest.approx(two_steps.raw)
    assert (replaced.interesting, replaced.not_interesting) == (0, 1)
    assert replaced.raw == pytest.approx(-P.category_step)  # старый вклад вычтен целиком, остался только новый


def test_old_marks_fade_by_half_each_half_life():
    state = add(None, "category", "interesting")
    assert effective_weight(state, T0 + HALF, "category") == pytest.approx(P.category_step / 2, abs=1e-4)
    assert effective_weight(state, T0 + 2 * HALF, "category") == pytest.approx(P.category_step / 4, abs=1e-4)


def test_fully_faded_weight_is_zero_but_counters_remain():
    state = add(None, "category", "interesting")
    assert effective_weight(state, T0 + 20 * HALF, "category") == 0.0  # ниже min_effective_weight
    assert state.interesting == 1


def test_recalculation_is_deterministic_and_order_independent():
    def build(order):
        state = None
        for now, value in order:
            state = apply_change(state, now, "category", add=value)
        return state

    a = (T0, "interesting")
    b = (T0 + timedelta(days=5), "not_interesting")
    c = (T0 + timedelta(days=9), "interesting")
    first = build([a, b, c])
    assert build([a, b, c]) == first  # повтор даёт то же состояние
    # Те же отметки, но вклады вычисляются к одному моменту: итог тот же при любом порядке событий
    at = T0 + timedelta(days=20)
    assert effective_weight(first, at, "category") == pytest.approx(
        P.category_step * (0.5 ** (20 / 30) - 0.5 ** (15 / 30) + 0.5 ** (11 / 30)), abs=1e-4
    )


def test_time_never_goes_backwards_for_weights():
    state = add(None, "category", "interesting", now=T0)
    assert effective_weight(state, T0 - timedelta(days=5), "category") == P.category_step  # без «роста» из прошлого


def test_weight_state_is_immutable():
    state = WeightState(0.0, 0, 0, T0)
    with pytest.raises(AttributeError):
        state.raw = 1.0  # type: ignore[misc]


def _cand(url_hash: str, source: str, category: str, age_minutes: float) -> NewsCandidate:
    return NewsCandidate(
        url_hash=url_hash,
        title=url_hash,
        url=f"https://news.test/{url_hash}",
        source_id=source,
        source_title=source,
        category=category,
        published_at=T0 - timedelta(minutes=age_minutes),
    )


def test_not_interesting_demotes_but_never_hides():
    items = [_cand("a", "x", "technology", 30), _cand("b", "y", "sport", 40)]
    adjustments = {"categories": {"technology": -P.category_max}, "sources": {"x": -P.source_max}}
    ranked = rank_news(items, ["technology", "sport"], T0, adjustments=adjustments)
    assert [r.item.url_hash for r in ranked] == ["b", "a"]  # понижена, но осталась в выдаче
    feedback = next(f for f in ranked[1].breakdown if f.id == "feedback")
    assert feedback.value == -DEFAULT_PARAMS.feedback_clamp
    assert len(ranked) == len(items)