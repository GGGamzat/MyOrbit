"""create tarot_draws and dice_rolls

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-12 18:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "tarot_draws",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("card_id", sa.SmallInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tarot_draws")),
        # Одна карта на день: уникальность на уровне БД, на ней держится ON CONFLICT DO NOTHING
        sa.UniqueConstraint("date", name=op.f("uq_tarot_draws_date")),
    )

    op.create_table(
        "dice_rolls",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("sides", sa.SmallInteger(), nullable=False),
        sa.Column("result", sa.SmallInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("result >= 1 AND result <= sides", name=op.f("ck_dice_rolls_result_in_range")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dice_rolls")),
    )


def downgrade() -> None:
    op.drop_table("dice_rolls")
    op.drop_table("tarot_draws")