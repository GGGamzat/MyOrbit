"""create news_items and news_source_status

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-13 12:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "news_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("url_hash", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("source_id", sa.String(length=50), nullable=False),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("category", sa.String(length=20), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_news_items")),
        # Уникальность на уровне БД: на ней держится INSERT ... ON CONFLICT при обновлении кэша
        sa.UniqueConstraint("url_hash", name=op.f("uq_news_items_url_hash")),
    )
    op.create_index("ix_news_items_published_at", "news_items", ["published_at"])

    op.create_table(
        "news_source_status",
        sa.Column("source_id", sa.String(length=50), nullable=False),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=200), nullable=True),
        sa.PrimaryKeyConstraint("source_id", name=op.f("pk_news_source_status")),
    )


def downgrade() -> None:
    op.drop_table("news_source_status")
    op.drop_index("ix_news_items_published_at", table_name="news_items")
    op.drop_table("news_items")