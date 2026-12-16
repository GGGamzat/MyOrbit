"""create news_feedback and news_adaptation_weights

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-14 12:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "news_feedback",
        sa.Column("url_hash", sa.String(length=64), nullable=False),
        sa.Column("value", sa.String(length=16), nullable=False),
        # Снимок на момент отметки: новость может уйти из кэша, а отметка и её вклад в веса остаются
        sa.Column("category", sa.String(length=20), nullable=False),
        sa.Column("source_id", sa.String(length=50), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("value IN ('interesting', 'not_interesting')", name=op.f("ck_news_feedback_value_valid")),
        sa.PrimaryKeyConstraint("url_hash", name=op.f("pk_news_feedback")),
    )
    op.create_index("ix_news_feedback_updated_at", "news_feedback", ["updated_at"])

    op.create_table(
        "news_adaptation_weights",
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("key", sa.String(length=50), nullable=False),
        sa.Column("raw_weight", sa.Double(), nullable=False),
        sa.Column("interesting_count", sa.Integer(), nullable=False),
        sa.Column("not_interesting_count", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('category', 'source')", name=op.f("ck_news_adaptation_weights_kind_valid")),
        sa.CheckConstraint(
            "interesting_count >= 0 AND not_interesting_count >= 0",
            name=op.f("ck_news_adaptation_weights_counts_non_negative"),
        ),
        sa.PrimaryKeyConstraint("kind", "key", name=op.f("pk_news_adaptation_weights")),
    )


def downgrade() -> None:
    op.drop_table("news_adaptation_weights")
    op.drop_index("ix_news_feedback_updated_at", table_name="news_feedback")
    op.drop_table("news_feedback")