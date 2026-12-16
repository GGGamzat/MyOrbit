from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, func, select, text, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adaptation import (
    ADAPTATION_NOTES,
    BASELINE_DEPTH,
    DEFAULT_ADAPTATION,
    RECENT_FEEDBACK_LIMIT,
)
from app.errors import AppError
from app.models import NewsAdaptationWeight, NewsFeedback, NewsItem
from app.news_sources import NEWS_RETENTION, SOURCE_BY_ID
from app.news_weights import DEFAULT_PARAMS
from app.schemas import (
    AdaptationOut,
    AdaptationResetOut,
    AdaptationRulesOut,
    AdaptationWeightOut,
    FeedbackOut,
    RecentFeedbackOut,
)
from app.services.adaptation_rules import (
    WeightState,
    apply_change,
    effective_weight,
    is_at_limit,
)
from app.services.news_ranking import CATEGORY_TITLES

# Любое изменение адаптации (отметка, снятие, сброс) выполняется под одним advisory-замком уровня транзакции.
# Приложение однопользовательское, поэтому общий замок проще и надёжнее блокировок строк: нет гонки
# «проверил — вставил» ни у отметки, ни у строки веса. Замок снимается при commit/rollback.
ADAPTATION_LOCK_KEY = 5_005_001


@dataclass(frozen=True, slots=True)
class AdaptationSnapshot:
    """Что адаптация даёт подбору прямо сейчас."""

    adjustments: dict[str, dict[str, float]]  # форма для rank_news: {"categories": {...}, "sources": {...}}
    active_weights: int                       # сколько ненулевых поправок
    marks_total: int
    marks_interesting: int
    marks_not_interesting: int

    @property
    def applied(self) -> bool:
        return self.active_weights > 0


async def _lock(session: AsyncSession) -> None:
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": ADAPTATION_LOCK_KEY})


def _state(row: NewsAdaptationWeight) -> WeightState:
    return WeightState(row.raw_weight, row.interesting_count, row.not_interesting_count, row.updated_at)


# ---------- Чтение ----------


async def load_snapshot(session: AsyncSession, now: datetime) -> AdaptationSnapshot:
    rows = list(await session.scalars(select(NewsAdaptationWeight)))
    adjustments: dict[str, dict[str, float]] = {"categories": {}, "sources": {}}
    active = 0
    for row in rows:
        weight = effective_weight(_state(row), now, row.kind)
        if weight != 0.0:
            adjustments["categories" if row.kind == "category" else "sources"][row.key] = weight
            active += 1
    total, interesting = (
        await session.execute(
            select(func.count(), func.count().filter(NewsFeedback.value == "interesting")).select_from(NewsFeedback)
        )
    ).one()
    return AdaptationSnapshot(adjustments, active, total, interesting, total - interesting)


async def load_feedback_values(session: AsyncSession, url_hashes: list[str]) -> dict[str, str]:
    if not url_hashes:
        return {}
    rows = await session.execute(
        select(NewsFeedback.url_hash, NewsFeedback.value).where(NewsFeedback.url_hash.in_(url_hashes))
    )
    return {url_hash: value for url_hash, value in rows}


def feedback_out(row: NewsFeedback) -> FeedbackOut:
    return FeedbackOut(
        id=row.url_hash,
        value=row.value,
        title=row.title,
        url=row.url,
        category=row.category,
        category_title=CATEGORY_TITLES.get(row.category, row.category),
        source_id=row.source_id,
        source_title=_source_title(row.source_id),
        marked_at=row.updated_at,
    )


def _source_title(source_id: str) -> str:
    source = SOURCE_BY_ID.get(source_id)
    return source.title if source else source_id


async def build_adaptation_out(session: AsyncSession, now: datetime) -> AdaptationOut:
    snapshot = await load_snapshot(session, now)
    rows = list(await session.scalars(select(NewsAdaptationWeight)))

    def weight_out(row: NewsAdaptationWeight, title: str) -> AdaptationWeightOut:
        state = _state(row)
        return AdaptationWeightOut(
            id=row.key,
            title=title,
            weight=effective_weight(state, now, row.kind),
            at_limit=is_at_limit(state, now, row.kind),
            interesting_count=row.interesting_count,
            not_interesting_count=row.not_interesting_count,
            updated_at=row.updated_at,
        )

    def shown(row: NewsAdaptationWeight) -> bool:
        # Строки без отметок и без влияния (остались после снятия) не показываем
        return row.interesting_count + row.not_interesting_count > 0 or effective_weight(_state(row), now, row.kind) != 0.0

    categories = [weight_out(r, CATEGORY_TITLES.get(r.key, r.key)) for r in rows if r.kind == "category" and shown(r)]
    sources = [weight_out(r, _source_title(r.key)) for r in rows if r.kind == "source" and shown(r)]
    for group in (categories, sources):
        group.sort(key=lambda w: (-abs(w.weight), w.id))

    recent_rows = await session.scalars(
        select(NewsFeedback)
        .order_by(NewsFeedback.updated_at.desc(), NewsFeedback.url_hash)
        .limit(RECENT_FEEDBACK_LIMIT)
    )
    p, rp = DEFAULT_ADAPTATION, DEFAULT_PARAMS
    return AdaptationOut(
        as_of=now,
        applied=snapshot.applied,
        marks_total=snapshot.marks_total,
        marks_interesting=snapshot.marks_interesting,
        marks_not_interesting=snapshot.marks_not_interesting,
        categories=categories,
        sources=sources,
        recent_feedback=[
            RecentFeedbackOut(**feedback_out(r).model_dump()) for r in recent_rows
        ],
        rules=AdaptationRulesOut(
            category_step=p.category_step,
            source_step=p.source_step,
            category_max=p.category_max,
            source_max=p.source_max,
            half_life_days=p.half_life_days,
            min_effective_weight=p.min_effective_weight,
            feedback_weight=rp.feedback_weight,
            feedback_clamp=rp.feedback_clamp,
            baseline_depth=BASELINE_DEPTH,
        ),
        notes=list(ADAPTATION_NOTES),
    )


# ---------- Изменение ----------


async def _find_visible_news(session: AsyncSession, news_id: str, now: datetime) -> NewsItem | None:
    """Новость, которую пользователь мог видеть в выдаче: тот же критерий, что у load_items."""
    return await session.scalar(
        select(NewsItem).where(
            NewsItem.url_hash == news_id,
            NewsItem.published_at >= now - NEWS_RETENTION,
            NewsItem.source_id.in_(list(SOURCE_BY_ID)),
        )
    )


async def _apply_weight(
    session: AsyncSession,
    kind: str,
    key: str,
    now: datetime,
    *,
    remove: tuple[str, datetime] | None,
    add: str | None,
) -> None:
    row = await session.get(NewsAdaptationWeight, (kind, key), populate_existing=True)
    new = apply_change(None if row is None else _state(row), now, kind, remove=remove, add=add)
    values = {
        "raw_weight": new.raw,
        "interesting_count": new.interesting,
        "not_interesting_count": new.not_interesting,
        "updated_at": new.updated_at,
    }
    stmt = pg_insert(NewsAdaptationWeight).values(kind=kind, key=key, **values)
    await session.execute(stmt.on_conflict_do_update(index_elements=["kind", "key"], set_=values))


async def set_feedback(session: AsyncSession, news_id: str, value: str, now: datetime) -> NewsFeedback:
    """Поставить или заменить отметку. Повтор того же значения ничего не меняет."""
    await _lock(session)
    existing = await session.get(NewsFeedback, news_id, populate_existing=True)

    if existing is not None and existing.value == value:
        await session.commit()  # просто освобождаем замок
        return existing

    if existing is not None:
        # Снимок категории и источника берём из отметки: веса менялись именно по ним
        category, source_id, title, url = existing.category, existing.source_id, existing.title, existing.url
        created_at = existing.created_at
        old: tuple[str, datetime] | None = (existing.value, existing.updated_at)
    else:
        item = await _find_visible_news(session, news_id, now)
        if item is None:
            raise AppError(
                "news_not_found",
                "Новость не найдена в текущей выдаче: отметить можно только показанные новости",
                status_code=404,
            )
        category, source_id, title, url = item.category, item.source_id, item.title, item.url
        created_at = now
        old = None

    await _apply_weight(session, "category", category, now, remove=old, add=value)
    await _apply_weight(session, "source", source_id, now, remove=old, add=value)

    values = {
        "value": value,
        "category": category,
        "source_id": source_id,
        "title": title,
        "url": url,
        "created_at": created_at,
        "updated_at": now,
    }
    stmt = pg_insert(NewsFeedback).values(url_hash=news_id, **values)
    await session.execute(
        stmt.on_conflict_do_update(index_elements=["url_hash"], set_={"value": value, "updated_at": now})
    )
    await session.commit()
    session.expire_all()  # expire_on_commit=False: иначе get отдал бы старый объект
    row = await session.get(NewsFeedback, news_id)
    assert row is not None
    return row


async def remove_feedback(session: AsyncSession, news_id: str, now: datetime) -> bool:
    """Снять отметку. Идемпотентно: False, если отметки не было."""
    await _lock(session)
    existing = await session.get(NewsFeedback, news_id, populate_existing=True)
    if existing is None:
        await session.commit()
        return False
    old = (existing.value, existing.updated_at)
    await _apply_weight(session, "category", existing.category, now, remove=old, add=None)
    await _apply_weight(session, "source", existing.source_id, now, remove=old, add=None)
    await session.execute(delete(NewsFeedback).where(NewsFeedback.url_hash == news_id))
    await session.commit()
    session.expire_all()
    return True


async def reset_adaptation(session: AsyncSession, now: datetime) -> AdaptationResetOut:
    """Полный сброс: веса, счётчики и история отметок. Профиль и кэш новостей не затрагиваются."""
    await _lock(session)
    marks = await session.execute(delete(NewsFeedback))
    weights = await session.execute(delete(NewsAdaptationWeight))
    await session.commit()
    session.expire_all()
    return AdaptationResetOut(
        removed_marks=marks.rowcount or 0, removed_weights=weights.rowcount or 0, reset_at=now
    )