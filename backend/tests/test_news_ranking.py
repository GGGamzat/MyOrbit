import random
from datetime import datetime, timedelta, timezone

import pytest

from app.news_weights import DEFAULT_PARAMS
from app.services.news_ranking import NewsCandidate, humanize_age, rank_news, recency_value

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)


def cand(url_hash: str, source: str, category: str, age_minutes: float = 0) -> NewsCandidate:
    return NewsCandidate(
        url_hash=url_hash,
        title=f"Новость {url_hash}",
        url=f"https://news.test/{url_hash}",
        source_id=source,
        source_title=source.upper(),
        category=category,
        published_at=NOW - timedelta(minutes=age_minutes),
    )


def order(ranked) -> list[str]:
    return [r.item.url_hash for r in ranked]


def factor(ranked_item, factor_id: str):
    return next(f for f in ranked_item.breakdown if f.id == factor_id)


def test_interest_outweighs_even_a_large_freshness_difference():
    old_match = cand("old", "x", "technology", age_minutes=6 * 24 * 60)
    fresh_other = cand("fresh", "y", "sport", age_minutes=1)
    assert order(rank_news([fresh_other, old_match], ["technology"], NOW)) == ["old", "fresh"]


def test_among_equal_interest_the_fresher_item_goes_first():
    older = cand("older", "x", "technology", 180)
    newer = cand("newer", "y", "technology", 30)
    assert order(rank_news([older, newer], ["technology"], NOW)) == ["newer", "older"]


def test_recency_halves_every_half_life():
    half = DEFAULT_PARAMS.recency_half_life_hours
    assert recency_value(timedelta(0), half) == 1.0
    assert recency_value(timedelta(hours=half), half) == pytest.approx(0.5)
    assert recency_value(timedelta(hours=2 * half), half) == pytest.approx(0.25)
    assert recency_value(timedelta(hours=-5), half) == 1.0  # «из будущего» не получает бонуса сверх максимума


def test_breakdown_explains_the_score_exactly():
    (ranked,) = rank_news([cand("a", "x", "technology", 12 * 60)], ["technology"], NOW)
    assert [f.id for f in ranked.breakdown] == ["interest", "recency", "diversity"]
    interest, recency, diversity = ranked.breakdown
    assert (interest.weight, interest.value, interest.contribution) == (DEFAULT_PARAMS.interest_weight, 1.0, 1.0)
    assert recency.value == 0.5 and recency.contribution == pytest.approx(0.5 * DEFAULT_PARAMS.recency_weight)
    assert diversity.value == 0 and diversity.contribution == 0
    assert ranked.score == pytest.approx(sum(f.contribution for f in ranked.breakdown))
    assert ranked.rank == 1


def test_reasons_are_human_readable_russian_phrases():
    matched, other = rank_news(
        [cand("a", "x", "technology", 120), cand("b", "y", "sport", 130)], ["technology"], NOW
    )
    assert matched.reasons == ("Совпадает с вашим интересом «Технологии»", "Опубликовано 2 часа назад")
    assert other.reasons == ("Категория «Спорт» не входит в ваши интересы", "Опубликовано 2 часа назад")


def test_repeated_source_is_penalised_so_sources_alternate():
    items = [
        cand("x1", "x", "technology", 10),
        cand("x2", "x", "technology", 20),
        cand("x3", "x", "technology", 30),
        cand("y1", "y", "technology", 40),
        cand("y2", "y", "technology", 50),
        cand("y3", "y", "technology", 60),
    ]
    ranked = rank_news(items, ["technology"], NOW)
    assert order(ranked) == ["x1", "y1", "x2", "y2", "x3", "y3"]
    x2 = ranked[2]
    assert factor(x2, "diversity").value == 1
    assert factor(x2, "diversity").contribution == pytest.approx(-DEFAULT_PARAMS.diversity_penalty)
    assert any(reason.startswith("Штраф за повтор источника «X»") for reason in x2.reasons)
    assert factor(ranked[1], "diversity").contribution == 0  # y1: первый из своего источника


def test_diversity_penalty_stops_growing_at_the_cap():
    items = [cand(f"x{i}", "x", "technology", i) for i in range(DEFAULT_PARAMS.diversity_max_repeats + 3)]
    last = rank_news(items, ["technology"], NOW)[-1]
    assert factor(last, "diversity").value == DEFAULT_PARAMS.diversity_max_repeats


def test_no_interests_gives_chronological_feed_without_other_factors():
    items = [cand("a", "x", "sport", 30), cand("b", "x", "technology", 10), cand("c", "x", "world", 20)]
    ranked = rank_news(items, [], NOW)
    assert order(ranked) == ["b", "c", "a"]  # свежие выше, штрафа за один источник нет
    assert [f.id for f in ranked[0].breakdown] == ["recency"]
    assert ranked[0].reasons[0] == "Интересы не выбраны: новости отсортированы по свежести"


def test_order_is_deterministic_and_independent_of_input_order():
    items = [cand(f"h{i}", f"s{i % 3}", ["technology", "sport", "world"][i % 3], i * 7) for i in range(12)]
    expected = order(rank_news(items, ["sport", "world"], NOW))
    rng = random.Random(7)
    for _ in range(5):
        shuffled = items[:]
        rng.shuffle(shuffled)
        assert order(rank_news(shuffled, ["sport", "world"], NOW)) == expected


def test_tie_break_is_newer_publication_then_url_hash():
    # Разница в секунду меньше точности балла (4 знака): баллы равны, решает дата публикации
    newer = NewsCandidate("h-new", "t", "https://n.test/1", "x", "X", "sport", NOW - timedelta(seconds=1))
    older = NewsCandidate("h-old", "t", "https://n.test/2", "y", "Y", "sport", NOW - timedelta(seconds=2))
    assert order(rank_news([older, newer], ["sport"], NOW)) == ["h-new", "h-old"]
    # Полностью равные баллы и даты: по url_hash по возрастанию, при любом порядке на входе
    b = cand("bbb", "x", "sport", 10)
    a = cand("aaa", "y", "sport", 10)
    assert order(rank_news([b, a], ["sport"], NOW)) == ["aaa", "bbb"]
    assert order(rank_news([a, b], ["sport"], NOW)) == ["aaa", "bbb"]


def test_limit_returns_the_top_of_the_ranking():
    items = [cand(f"h{i}", f"s{i}", "technology", i) for i in range(5)]
    full = order(rank_news(items, ["technology"], NOW))
    assert order(rank_news(items, ["technology"], NOW, limit=2)) == full[:2]
    assert rank_news([], ["technology"], NOW) == []


def test_adjustments_hook_changes_order_and_is_explained():
    a = cand("a", "x", "technology", 60)
    b = cand("b", "y", "sport", 50)
    assert order(rank_news([a, b], ["technology"], NOW)) == ["a", "b"]
    adjustments = {"categories": {"sport": 1.0}, "sources": {"y": 0.5}}
    ranked = rank_news([a, b], ["technology"], NOW, adjustments=adjustments)
    assert order(ranked) == ["b", "a"]
    assert factor(ranked[0], "feedback").value == DEFAULT_PARAMS.feedback_clamp  # сумма 1.5 ограничена до 1
    assert "Учтены ваши отметки (+1.00)" in ranked[0].reasons
    assert "feedback" not in [f.id for f in rank_news([a, b], ["technology"], NOW)[0].breakdown]


@pytest.mark.parametrize(
    "delta,expected",
    [
        (timedelta(seconds=30), "только что"),
        (timedelta(minutes=1), "1 минуту назад"),
        (timedelta(minutes=5), "5 минут назад"),
        (timedelta(minutes=21), "21 минуту назад"),
        (timedelta(minutes=12), "12 минут назад"),
        (timedelta(hours=1), "1 час назад"),
        (timedelta(hours=2), "2 часа назад"),
        (timedelta(hours=5), "5 часов назад"),
        (timedelta(hours=21), "21 час назад"),
        (timedelta(hours=24), "1 день назад"),
        (timedelta(hours=50), "2 дня назад"),
        (timedelta(days=11), "11 дней назад"),
        (timedelta(minutes=-3), "только что"),
    ],
)
def test_humanize_age(delta, expected):
    assert humanize_age(delta) == expected