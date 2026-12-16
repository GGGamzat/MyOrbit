import math
from datetime import datetime, timedelta

import httpx
from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adaptation import BASELINE_DEPTH, DEFAULT_ADAPTATION
from app.config import settings
from app.errors import AppError
from app.models import NewsItem, NewsSourceStatus, Profile
from app.news_sources import (
    MAX_CANDIDATES,
    NEWS_ATTRIBUTION,
    NEWS_RETENTION,
    REFRESH_COOLDOWN,
    SOURCE_BY_ID,
    SOURCES,
)
from app.news_weights import DEFAULT_PARAMS
from app.schemas import (
    NewsAdaptationOut,
    NewsFactorOut,
    NewsItemOut,
    NewsOut,
    NewsProfileSnapshotOut,
    NewsSourceOut,
    RankingFactorInfoOut,
    RankingInfoOut,
)
from app.services import adaptation as adaptation_service
from app.services.news_fetch import fetch_all
from app.services.news_ranking import CATEGORY_TITLES, NewsCandidate, RankedNews, is_personalized, rank_news

SOURCE_IDS = list(SOURCE_BY_ID)


def cache_ttl() -> timedelta:
    return timedelta(minutes=settings.news_ttl_minutes)


async def load_statuses(session: AsyncSession) -> dict[str, NewsSourceStatus]:
    rows = await session.scalars(select(NewsSourceStatus))
    return {row.source_id: row for row in rows}


def cache_is_fresh(statuses: dict[str, NewsSourceStatus], now: datetime, ttl: timedelta) -> bool:
    """Кэш свежий, если КАЖДУЮ ленту из справочника опрашивали менее TTL назад.
    Считаем по последней попытке, а не по последнему успеху: упавшую ленту не опрашиваем при каждом запросе.
    Лента без записи (новая в справочнике) делает кэш устаревшим."""
    for source in SOURCES:
        status = statuses.get(source.id)
        if status is None or now - status.last_attempt_at >= ttl:
            return False
    return True


def cooldown_remaining(statuses: dict[str, NewsSourceStatus], now: datetime) -> timedelta:
    attempts = [s.last_attempt_at for sid, s in statuses.items() if sid in SOURCE_BY_ID]
    if not attempts:
        return timedelta(0)
    return max(REFRESH_COOLDOWN - (now - max(attempts)), timedelta(0))


async def refresh_cache(session: AsyncSession, client: httpx.AsyncClient, now: datetime) -> None:
    """Опрашивает все ленты и одной транзакцией обновляет кэш.

    Параллельные обновления безопасны: всё делается атомарными INSERT ... ON CONFLICT, то есть
    «проверил — вставил» с гонкой нет. Худший случай: два запроса одновременно сходят в сеть.
    """
    results = await fetch_all(client, SOURCES, now)
    cutoff = now - NEWS_RETENTION

    rows: dict[str, dict] = {}
    for result in results:  # порядок как в SOURCES: если одна ссылка есть в двух лентах, побеждает первая
        for item in result.items:
            if item.published_at >= cutoff and item.url_hash not in rows:
                rows[item.url_hash] = {
                    "url_hash": item.url_hash,
                    "title": item.title,
                    "source_id": item.source_id,
                    "url": item.url,
                    "category": item.category,
                    "published_at": item.published_at,
                    "fetched_at": now,
                }
    if rows:
        stmt = pg_insert(NewsItem).values(list(rows.values()))
        stmt = stmt.on_conflict_do_update(
            index_elements=["url_hash"],
            # источник, категория и дата публикации остаются первыми: категория не «прыгает» между обновлениями
            set_={"title": stmt.excluded.title, "fetched_at": stmt.excluded.fetched_at},
        )
        await session.execute(stmt)

    for result in results:
        values = {"source_id": result.source.id, "last_attempt_at": now}
        if result.ok:
            values |= {"last_success_at": now, "last_error": None}
            update = {"last_attempt_at": now, "last_success_at": now, "last_error": None}
        else:
            values |= {"last_error": result.error}
            update = {"last_attempt_at": now, "last_error": result.error}  # last_success_at не трогаем
        stmt = pg_insert(NewsSourceStatus).values(**values)
        await session.execute(stmt.on_conflict_do_update(index_elements=["source_id"], set_=update))

    # Чистка: записи старше недели и записи лент, которых больше нет в справочнике.
    # Отметки пользователя (news_feedback) хранят собственный снимок и от чистки кэша не зависят
    await session.execute(
        delete(NewsItem)
        .where(or_(NewsItem.published_at < cutoff, NewsItem.source_id.not_in(SOURCE_IDS)))
        .execution_options(synchronize_session=False)
    )
    await session.execute(
        delete(NewsSourceStatus)
        .where(NewsSourceStatus.source_id.not_in(SOURCE_IDS))
        .execution_options(synchronize_session=False)
    )
    await session.commit()
    session.expire_all()  # expire_on_commit=False: без этого повторное чтение отдало бы старые объекты


async def load_items(session: AsyncSession, now: datetime) -> list[NewsItem]:
    stmt = (
        select(NewsItem)
        .where(NewsItem.published_at >= now - NEWS_RETENTION, NewsItem.source_id.in_(SOURCE_IDS))
        .order_by(NewsItem.published_at.desc(), NewsItem.url_hash)
        .limit(MAX_CANDIDATES)
    )
    return list(await session.scalars(stmt))


def build_sources_out(statuses: dict[str, NewsSourceStatus]) -> list[NewsSourceOut]:
    out: list[NewsSourceOut] = []
    for source in SOURCES:
        status = statuses.get(source.id)
        if status is None:  # защитная ветка: после обновления запись есть у каждой ленты
            error, attempt, success = "Источник ещё не опрашивался", None, None
        else:
            error, attempt, success = status.last_error, status.last_attempt_at, status.last_success_at
        out.append(
            NewsSourceOut(
                id=source.id,
                title=source.title,
                category=source.category,
                language=source.language,
                status="ok" if error is None else "error",
                last_attempt_at=attempt,
                last_success_at=success,
                error=error,
            )
        )
    return out


def _candidate(row: NewsItem) -> NewsCandidate:
    return NewsCandidate(
        url_hash=row.url_hash,
        title=row.title,
        url=row.url,
        source_id=row.source_id,
        source_title=SOURCE_BY_ID[row.source_id].title,
        category=row.category,
        published_at=row.published_at,
    )


def _item_out(ranked: RankedNews, feedback: str | None, position_without_adaptation: int | None) -> NewsItemOut:
    item = ranked.item
    return NewsItemOut(
        id=item.url_hash,
        title=item.title,
        url=item.url,
        source_id=item.source_id,
        source_title=item.source_title,
        category=item.category,
        category_title=CATEGORY_TITLES.get(item.category, item.category),
        published_at=item.published_at,
        rank=ranked.rank,
        score=ranked.score,
        reasons=list(ranked.reasons),
        breakdown=[
            NewsFactorOut(
                id=f.id, title=f.title, weight=f.weight, value=f.value, contribution=f.contribution
            )
            for f in ranked.breakdown
        ],
        feedback=feedback,
        position_without_adaptation=position_without_adaptation,
    )


def _adaptation_summary(snapshot: adaptation_service.AdaptationSnapshot, moved: int) -> str:
    if snapshot.marks_total == 0:
        return "Отметок пока нет: порядок не адаптирован."
    if not snapshot.applied:
        return (
            f"Отметок: {snapshot.marks_total}, но их влияние полностью затухло: "
            "порядок такой же, как без адаптации."
        )
    return (
        f"Учтены ваши отметки ({snapshot.marks_total}): поправки категорий и источников применены. "
        f"Порядок отличается от подборки без адаптации у показанных новостей: {moved}."
    )


async def get_news(
    session: AsyncSession,
    client: httpx.AsyncClient,
    profile: Profile,
    now: datetime,
    limit: int,
    category: str | None,
    *,
    force: bool,
) -> NewsOut:
    """Единая точка для GET /api/news и POST /api/news/refresh: сначала кэш, потом подбор на лету."""
    statuses = await load_statuses(session)
    if force:
        remaining = cooldown_remaining(statuses, now)
        if remaining > timedelta(0):
            raise AppError(
                "refresh_too_soon",
                f"Принудительное обновление возможно не чаще раза в {int(REFRESH_COOLDOWN.total_seconds())} с. "
                f"Повторите через {math.ceil(remaining.total_seconds())} с.",
                status_code=429,
            )
        await refresh_cache(session, client, now)
        statuses = await load_statuses(session)
    elif not cache_is_fresh(statuses, now, cache_ttl()):
        await refresh_cache(session, client, now)
        statuses = await load_statuses(session)

    rows = await load_items(session, now)
    sources = build_sources_out(statuses)
    any_source_ok = any(s.status == "ok" for s in sources)
    if not rows and not any_source_ok:
        raise AppError(
            "news_unavailable",
            "Источники новостей сейчас недоступны, а сохранённых новостей нет. Попробуйте позже.",
            status_code=503,
        )

    interests = list(profile.interests)
    snapshot = await adaptation_service.load_snapshot(session, now)
    adjustments = snapshot.adjustments
    candidates = [_candidate(r) for r in rows if category is None or r.category == category]
    ranked = rank_news(candidates, interests, now, adjustments=adjustments, limit=limit)

    # Сравнение с подборкой этапа 4 (без отметок) на тех же кандидатах. Считаем глубже limit,
    # чтобы у каждой показанной новости было известно прежнее место; без адаптации порядок тот же
    baseline_positions: dict[str, int] = {}
    if snapshot.applied:
        baseline = rank_news(candidates, interests, now, limit=max(limit, BASELINE_DEPTH))
        baseline_positions = {r.item.url_hash: r.rank for r in baseline}
    marks = await adaptation_service.load_feedback_values(session, [r.item.url_hash for r in ranked])

    items: list[NewsItemOut] = []
    moved = 0
    for r in ranked:
        position = baseline_positions.get(r.item.url_hash) if snapshot.applied else r.rank
        if position != r.rank:
            moved += 1
        items.append(_item_out(r, marks.get(r.item.url_hash), position))

    return NewsOut(
        items=items,
        sources=sources,
        fetched_at=max((s.last_success_at for s in sources if s.last_success_at), default=None),
        # Ни одна лента не ответила в последней попытке, но кэш есть: показываем его и честно предупреждаем
        stale=not any_source_ok,
        profile_snapshot=NewsProfileSnapshotOut(
            interests=interests,
            mode="personalized" if is_personalized(interests, adjustments) else "chronological",
            profile_updated_at=profile.updated_at,
        ),
        adaptation=NewsAdaptationOut(
            applied=snapshot.applied,
            marks_total=snapshot.marks_total,
            marks_interesting=snapshot.marks_interesting,
            marks_not_interesting=snapshot.marks_not_interesting,
            active_weights=snapshot.active_weights,
            items_moved=moved,
            summary=_adaptation_summary(snapshot, moved),
        ),
        attribution=NEWS_ATTRIBUTION,
    )


def build_ranking_info() -> RankingInfoOut:
    p = DEFAULT_PARAMS
    a = DEFAULT_ADAPTATION
    half = f"{p.recency_half_life_hours:g}"
    return RankingInfoOut(
        factors=[
            RankingFactorInfoOut(
                id="interest",
                title="Совпадение с интересами",
                weight=p.interest_weight,
                description="Основной фактор: категория источника входит в выбранные вами интересы.",
                formula="вес × (1, если категория в ваших интересах, иначе 0)",
            ),
            RankingFactorInfoOut(
                id="recency",
                title="Свежесть",
                weight=p.recency_weight,
                description=f"Чем новее публикация, тем выше значение: оно уменьшается вдвое каждые {half} ч.",
                formula=f"вес × 0.5^(возраст в часах / {half})",
            ),
            RankingFactorInfoOut(
                id="diversity",
                title="Разнообразие источников",
                weight=-p.diversity_penalty,
                description=(
                    "Штраф за каждую новость того же источника, уже стоящую выше в подборке "
                    f"(учитывается не более {p.diversity_max_repeats} повторов)."
                ),
                formula="(−штраф) × число новостей этого источника выше",
            ),
            RankingFactorInfoOut(
                id="feedback",
                title="Ваши отметки",
                weight=p.feedback_weight,
                description=(
                    "Появляется после отметок «интересно» / «не интересно»: к новости применяются вес её "
                    "категории и вес её источника, накопленные из ваших отметок. Фактор только сдвигает "
                    "новости выше или ниже и ничего не скрывает. Без отметок (и после сброса) его нет."
                ),
                formula=(
                    f"вес × clamp(вес категории + вес источника; −{p.feedback_clamp:g}…+{p.feedback_clamp:g}); "
                    f"каждая отметка меняет вес категории на ±{a.category_step:g} (предел ±{a.category_max:g}), "
                    f"источника на ±{a.source_step:g} (предел ±{a.source_max:g}); "
                    f"вклад отметки уменьшается вдвое каждые {a.half_life_days:g} дн."
                ),
            ),
        ],
        parameters={
            "recency_half_life_hours": p.recency_half_life_hours,
            "diversity_max_repeats": p.diversity_max_repeats,
            "feedback_clamp": p.feedback_clamp,
            "feedback_category_step": a.category_step,
            "feedback_source_step": a.source_step,
            "feedback_category_max": a.category_max,
            "feedback_source_max": a.source_max,
            "feedback_half_life_days": a.half_life_days,
            "cache_ttl_minutes": settings.news_ttl_minutes,
            "refresh_cooldown_seconds": int(REFRESH_COOLDOWN.total_seconds()),
            "retention_days": NEWS_RETENTION.days,
        },
        tie_break=["более свежая публикация", "идентификатор новости (url_hash) по возрастанию"],
        notes=[
            "Интересы не выбраны: лента хронологическая, учитывается только свежесть.",
            "Возраст и знак зодиака в подборе не используются: сигналы профиля и поведения — интересы и ваши отметки.",
            "Порядок считается заново при каждом запросе, поэтому смена интересов и новые отметки действуют сразу.",
            "Подробности адаптации (веса, правила, последние отметки) и её сброс: /api/news/adaptation.",
        ],
    )