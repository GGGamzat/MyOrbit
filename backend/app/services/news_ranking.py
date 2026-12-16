"""Подбор новостей. Чистая функция: от БД, сети, текущего времени и случайности не зависит.

Балл новости = сумма вкладов факторов, вклад = вес × значение (см. app/news_weights.py).
Разнообразие зависит от уже выбранных выше новостей, поэтому порядок строится жадно:
на каждом шаге берётся лучшая из оставшихся с учётом того, что уже выбрано.
"""

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.interests import INTERESTS
from app.news_weights import DEFAULT_PARAMS, FACTOR_ORDER, FACTOR_TITLES, RankingParams

CATEGORY_TITLES: dict[str, str] = {i["id"]: i["title"] for i in INTERESTS}

# Форма поправок для этапа 5: {"categories": {"sport": -0.4}, "sources": {"rbc": 0.2}}
Adjustments = Mapping[str, Mapping[str, float]]


@dataclass(frozen=True, slots=True)
class NewsCandidate:
    url_hash: str
    title: str
    url: str
    source_id: str
    source_title: str
    category: str
    published_at: datetime


@dataclass(frozen=True, slots=True)
class FactorValue:
    id: str
    title: str
    weight: float
    value: float
    contribution: float


@dataclass(frozen=True, slots=True)
class RankedNews:
    item: NewsCandidate
    rank: int
    score: float
    reasons: tuple[str, ...]
    breakdown: tuple[FactorValue, ...]


def _plural(n: int, one: str, few: str, many: str) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def humanize_age(age: timedelta) -> str:
    seconds = max(int(age.total_seconds()), 0)
    if seconds < 60:
        return "только что"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} {_plural(minutes, 'минуту', 'минуты', 'минут')} назад"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} {_plural(hours, 'час', 'часа', 'часов')} назад"
    days = hours // 24
    return f"{days} {_plural(days, 'день', 'дня', 'дней')} назад"


def recency_value(age: timedelta, half_life_hours: float) -> float:
    """Экспоненциальное затухание: за период полураспада значение падает вдвое. Будущее считается «сейчас»."""
    hours = max(age.total_seconds(), 0.0) / 3600
    return math.pow(0.5, hours / half_life_hours)


def _factor(factor_id: str, weight: float, value: float) -> FactorValue:
    # Округляем при создании: порядок, баллы и то, что видит пользователь, согласованы до последнего знака
    value = round(value, 4)
    contribution = round(weight * value, 4) + 0.0  # «+ 0.0» превращает -0.0 в 0.0
    return FactorValue(factor_id, FACTOR_TITLES[factor_id], weight, value, contribution)


def _signed(x: float) -> str:
    return f"{'+' if x > 0 else '−'}{abs(x):.2f}"


def is_personalized(interests: Sequence[str], adjustments: Adjustments | None = None) -> bool:
    """Персональный режим включается интересами или поправками; иначе лента хронологическая."""
    adjustments = adjustments or {}
    return bool(interests) or bool(adjustments.get("categories") or adjustments.get("sources"))


def rank_news(
    candidates: Sequence[NewsCandidate],
    interests: Sequence[str],
    now: datetime,
    *,
    adjustments: Adjustments | None = None,
    params: RankingParams = DEFAULT_PARAMS,
    limit: int | None = None,
) -> list[RankedNews]:
    """Возвращает не более `limit` новостей в порядке показа с баллом, причинами и разбивкой по факторам.

    Режимы:
    * интересов и поправок нет: хронологическая лента (только свежесть), причина «Интересы не выбраны»;
    * иначе: интересы + свежесть + разнообразие (+ поправки по отметкам, этап 5).
    Тай-брейк при равных баллах: более свежая публикация, затем url_hash по возрастанию.
    """
    interest_set = set(interests)
    adjustments = adjustments or {}
    category_adj = adjustments.get("categories", {})
    source_adj = adjustments.get("sources", {})
    has_adjustments = bool(category_adj or source_adj)
    personalized = is_personalized(interests, adjustments)

    # Факторы, не зависящие от порядка выдачи, считаем один раз на кандидата
    static: list[dict[str, FactorValue]] = []
    for c in candidates:
        factors: dict[str, FactorValue] = {}
        if personalized:
            factors["interest"] = _factor("interest", params.interest_weight, 1.0 if c.category in interest_set else 0.0)
        age = now - c.published_at
        factors["recency"] = _factor(
            "recency", params.recency_weight, recency_value(age, params.recency_half_life_hours)
        )
        if has_adjustments:
            adj = category_adj.get(c.category, 0.0) + source_adj.get(c.source_id, 0.0)
            clamp = params.feedback_clamp
            factors["feedback"] = _factor("feedback", params.feedback_weight, max(-clamp, min(clamp, adj)))
        static.append(factors)

    target = len(candidates) if limit is None else min(limit, len(candidates))
    remaining = list(range(len(candidates)))
    picked_per_source: Counter[str] = Counter()
    result: list[RankedNews] = []

    while remaining and len(result) < target:
        best: tuple[tuple, int, dict[str, FactorValue], float] | None = None
        for idx in remaining:
            c = candidates[idx]
            factors = dict(static[idx])
            if personalized:
                repeats = min(picked_per_source[c.source_id], params.diversity_max_repeats)
                factors["diversity"] = _factor("diversity", -params.diversity_penalty, float(repeats))
            score = round(sum(f.contribution for f in factors.values()), 4)
            key = (-score, -c.published_at.timestamp(), c.url_hash)
            if best is None or key < best[0]:
                best = (key, idx, factors, score)
        assert best is not None
        _, idx, factors, score = best
        c = candidates[idx]
        reasons = _reasons(c, interest_set, personalized, factors, now, picked_per_source[c.source_id])
        result.append(
            RankedNews(
                item=c,
                rank=len(result) + 1,
                score=score,
                reasons=tuple(reasons),
                breakdown=tuple(factors[f] for f in FACTOR_ORDER if f in factors),
            )
        )
        picked_per_source[c.source_id] += 1
        remaining.remove(idx)
    return result


def _reasons(
    c: NewsCandidate,
    interest_set: set[str],
    personalized: bool,
    factors: dict[str, FactorValue],
    now: datetime,
    repeats_above: int,
) -> list[str]:
    reasons: list[str] = []
    category_title = CATEGORY_TITLES.get(c.category, c.category)
    if not personalized:
        reasons.append("Интересы не выбраны: новости отсортированы по свежести")
    elif c.category in interest_set:
        reasons.append(f"Совпадает с вашим интересом «{category_title}»")
    elif interest_set:
        reasons.append(f"Категория «{category_title}» не входит в ваши интересы")
    reasons.append(f"Опубликовано {humanize_age(now - c.published_at)}")
    diversity = factors.get("diversity")
    if diversity is not None and diversity.contribution < 0:
        word = _plural(repeats_above, "новость", "новости", "новостей")
        reasons.append(
            f"Штраф за повтор источника «{c.source_title}»: выше уже {repeats_above} {word} "
            f"({_signed(diversity.contribution)})"
        )
    feedback = factors.get("feedback")
    if feedback is not None and feedback.contribution != 0:
        reasons.append(f"Учтены ваши отметки ({_signed(feedback.contribution)})")
    return reasons