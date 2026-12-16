import datetime as dt

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

PROFILE_ID = 1  # единственный локальный профиль

# Модуль datetime импортирован целиком: у HabitCheck и TarotDraw есть поле `date`,
# и в теле класса имя `date` в аннотации указывало бы уже на колонку


class Profile(Base):
    __tablename__ = "profiles"
    # Итоговое имя: ck_profiles_single_row. В таблице физически возможна только строка id = 1
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    birth_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    interests: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Habit(Base):
    __tablename__ = "habits"
    __table_args__ = (
        # Итоговое имя: ck_habits_title_length
        CheckConstraint("char_length(title) BETWEEN 1 AND 60", name="title_length"),
        # Уникальность названий среди активных привычек, без учёта регистра (через title_key)
        Index(
            "uq_habits_active_title_key",
            "title_key",
            unique=True,
            postgresql_where=text("archived_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(60), nullable=False)
    # title.casefold(): casefold может удлинить строку (ß → ss), поэтому запас по длине
    title_key: Mapped[str] = mapped_column(String(200), nullable=False)
    emoji: Mapped[str | None] = mapped_column(String(16), nullable=True)
    color: Mapped[str | None] = mapped_column(String(7), nullable=True)  # "#rrggbb"
    # Первый день, который можно отметить: «сегодня» на момент создания привычки
    start_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    archived_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class HabitCheck(Base):
    __tablename__ = "habit_checks"
    __table_args__ = (
        UniqueConstraint("habit_id", "date", name="uq_habit_checks_habit_id_date"),
        Index("ix_habit_checks_date", "date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    habit_id: Mapped[int] = mapped_column(ForeignKey("habits.id", ondelete="CASCADE"), nullable=False)
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TarotDraw(Base):
    """Карта дня. Уникальность `date` гарантирует «одна карта на день» даже при параллельных запросах."""

    __tablename__ = "tarot_draws"
    __table_args__ = (UniqueConstraint("date", name="uq_tarot_draws_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    card_id: Mapped[int] = mapped_column(SmallInteger, nullable=False)  # id из app/tarot.py
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DiceRoll(Base):
    __tablename__ = "dice_rolls"
    # Итоговое имя: ck_dice_rolls_result_in_range. Результат вне 1..sides не попадёт в таблицу
    __table_args__ = (CheckConstraint("result >= 1 AND result <= sides", name="result_in_range"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    sides: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    result: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class NewsItem(Base):
    """Сырая новость из RSS/Atom: только заголовок, ссылка, источник, категория и время публикации.
    Порядок и объяснения считаются на лету, поэтому в кэше нет ничего, что зависит от пользователя."""

    __tablename__ = "news_items"
    __table_args__ = (
        UniqueConstraint("url_hash", name="uq_news_items_url_hash"),
        Index("ix_news_items_published_at", "published_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    url_hash: Mapped[str] = mapped_column(String(64), nullable=False)  # sha256 нормализованного URL
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    source_id: Mapped[str] = mapped_column(String(50), nullable=False)  # id из app/news_sources.py
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    category: Mapped[str] = mapped_column(String(20), nullable=False)
    published_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fetched_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class NewsSourceStatus(Base):
    """Итог последней попытки опроса ленты. Нужен и для TTL, и для показа ошибок в интерфейсе."""

    __tablename__ = "news_source_status"

    source_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    last_attempt_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_success_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(200), nullable=True)


class NewsFeedback(Base):
    """Отметка пользователя «интересно / не интересно». Одна отметка на новость (PK = url_hash).

    category, source_id, title и url сохранены на момент отметки: новость может покинуть кэш (старше 7 дней),
    а вклад отметки в веса всё равно нужно уметь отменить. Поэтому ссылки на news_items нет.
    Время и значение «сейчас» задаёт приложение (get_now), а не БД: так поведение воспроизводимо в тестах.
    """

    __tablename__ = "news_feedback"
    __table_args__ = (
        # Итоговое имя: ck_news_feedback_value_valid
        CheckConstraint("value IN ('interesting', 'not_interesting')", name="value_valid"),
        Index("ix_news_feedback_updated_at", "updated_at"),
    )

    url_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(16), nullable=False)
    category: Mapped[str] = mapped_column(String(20), nullable=False)
    source_id: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class NewsAdaptationWeight(Base):
    """Вес категории или источника, накопленный из отметок.

    raw_weight: линейная сумма вкладов отметок, приведённая к моменту updated_at, БЕЗ ограничения по пределу.
    Предел и затухание применяются при чтении (services/adaptation_rules.py). Поэтому снятие или замена
    отметки возвращает вес точно, даже если он был упёрт в предел. Счётчики показывают число действующих отметок.
    """

    __tablename__ = "news_adaptation_weights"
    __table_args__ = (
        # Итоговые имена: ck_news_adaptation_weights_kind_valid, ck_news_adaptation_weights_counts_non_negative
        CheckConstraint("kind IN ('category', 'source')", name="kind_valid"),
        CheckConstraint("interesting_count >= 0 AND not_interesting_count >= 0", name="counts_non_negative"),
    )

    kind: Mapped[str] = mapped_column(String(10), primary_key=True)  # category | source
    key: Mapped[str] = mapped_column(String(50), primary_key=True)  # id категории или источника
    raw_weight: Mapped[float] = mapped_column(Double, nullable=False)
    interesting_count: Mapped[int] = mapped_column(Integer, nullable=False)
    not_interesting_count: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)