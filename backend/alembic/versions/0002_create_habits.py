"""create habits and habit_checks

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-12 15:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "habits",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=60), nullable=False),
        sa.Column("title_key", sa.String(length=200), nullable=False),
        sa.Column("emoji", sa.String(length=16), nullable=True),
        sa.Column("color", sa.String(length=7), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("char_length(title) BETWEEN 1 AND 60", name=op.f("ck_habits_title_length")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_habits")),
    )
    # Среди активных привычек название уникально без учёта регистра; архивные не мешают
    op.create_index(
        "uq_habits_active_title_key",
        "habits",
        ["title_key"],
        unique=True,
        postgresql_where=sa.text("archived_at IS NULL"),
    )

    op.create_table(
        "habit_checks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("habit_id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["habit_id"], ["habits.id"], name=op.f("fk_habit_checks_habit_id_habits"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_habit_checks")),
        # Уникальный индекс (habit_id, date) обслуживает и выборки по диапазону дат одной привычки
        sa.UniqueConstraint("habit_id", "date", name=op.f("uq_habit_checks_habit_id_date")),
    )
    # Для календаря: отметки всех привычек за диапазон дат
    op.create_index(op.f("ix_habit_checks_date"), "habit_checks", ["date"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_habit_checks_date"), table_name="habit_checks")
    op.drop_table("habit_checks")
    op.drop_index("uq_habits_active_title_key", table_name="habits", postgresql_where=sa.text("archived_at IS NULL"))
    op.drop_table("habits")