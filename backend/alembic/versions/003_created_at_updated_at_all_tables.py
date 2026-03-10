"""Add created_at and updated_at to all tables

Revision ID: 003
Revises: 002
Create Date: 2025-03-08

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Timestamp column with server default for new rows and backfill of existing rows
TS = sa.DateTime(timezone=True)
TS_DEFAULT = sa.text("now()")


def upgrade() -> None:
    # Tables that already have created_at: add updated_at only
    op.add_column("clients", sa.Column("updated_at", TS, server_default=TS_DEFAULT, nullable=True))
    op.add_column("meta_authorizations", sa.Column("updated_at", TS, server_default=TS_DEFAULT, nullable=True))
    op.add_column("campaigns", sa.Column("updated_at", TS, server_default=TS_DEFAULT, nullable=True))
    op.add_column("leads", sa.Column("updated_at", TS, server_default=TS_DEFAULT, nullable=True))

    # Tables missing both: add created_at and updated_at
    op.add_column("adsets", sa.Column("created_at", TS, server_default=TS_DEFAULT, nullable=True))
    op.add_column("adsets", sa.Column("updated_at", TS, server_default=TS_DEFAULT, nullable=True))

    op.add_column("creatives", sa.Column("created_at", TS, server_default=TS_DEFAULT, nullable=True))
    op.add_column("creatives", sa.Column("updated_at", TS, server_default=TS_DEFAULT, nullable=True))

    op.add_column("ads", sa.Column("created_at", TS, server_default=TS_DEFAULT, nullable=True))
    op.add_column("ads", sa.Column("updated_at", TS, server_default=TS_DEFAULT, nullable=True))

    op.add_column("events", sa.Column("created_at", TS, server_default=TS_DEFAULT, nullable=True))
    op.add_column("events", sa.Column("updated_at", TS, server_default=TS_DEFAULT, nullable=True))

    op.add_column("clicks", sa.Column("created_at", TS, server_default=TS_DEFAULT, nullable=True))
    op.add_column("clicks", sa.Column("updated_at", TS, server_default=TS_DEFAULT, nullable=True))

    op.add_column("conversions", sa.Column("created_at", TS, server_default=TS_DEFAULT, nullable=True))
    op.add_column("conversions", sa.Column("updated_at", TS, server_default=TS_DEFAULT, nullable=True))

    op.add_column("ad_insights", sa.Column("created_at", TS, server_default=TS_DEFAULT, nullable=True))
    op.add_column("ad_insights", sa.Column("updated_at", TS, server_default=TS_DEFAULT, nullable=True))


def downgrade() -> None:
    op.drop_column("ad_insights", "updated_at")
    op.drop_column("ad_insights", "created_at")
    op.drop_column("conversions", "updated_at")
    op.drop_column("conversions", "created_at")
    op.drop_column("clicks", "updated_at")
    op.drop_column("clicks", "created_at")
    op.drop_column("events", "updated_at")
    op.drop_column("events", "created_at")
    op.drop_column("ads", "updated_at")
    op.drop_column("ads", "created_at")
    op.drop_column("creatives", "updated_at")
    op.drop_column("creatives", "created_at")
    op.drop_column("adsets", "updated_at")
    op.drop_column("adsets", "created_at")
    op.drop_column("leads", "updated_at")
    op.drop_column("campaigns", "updated_at")
    op.drop_column("meta_authorizations", "updated_at")
    op.drop_column("clients", "updated_at")
