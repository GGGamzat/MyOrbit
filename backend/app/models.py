import datetime as dt

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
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