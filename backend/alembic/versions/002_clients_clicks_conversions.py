"""Add client website_url, pixel_id, page_id; campaign budget; clicks, conversions tables

Revision ID: 002
Revises: 001
Create Date: 2025-03-08

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("clients", sa.Column("website_url", sa.Text(), nullable=True))
    op.add_column("clients", sa.Column("pixel_id", sa.Text(), nullable=True))
    op.add_column("clients", sa.Column("page_id", sa.Text(), nullable=True))

    op.add_column("campaigns", sa.Column("budget", sa.Numeric(12, 2), nullable=True))
    op.execute("UPDATE campaigns SET status = 'DRAFT' WHERE status = 'draft'")
    op.execute("UPDATE campaigns SET status = 'ACTIVE' WHERE status = 'active'")
    op.execute("UPDATE campaigns SET status = 'PAUSED' WHERE status = 'paused'")
    op.alter_column(
        "campaigns",
        "status",
        existing_type=sa.Text(),
        server_default=sa.text("'DRAFT'"),
    )

    op.create_table(
        "clicks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("campaign_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ad_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("fbclid", sa.Text(), nullable=True),
        sa.Column("ip_address", sa.Text(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.ForeignKeyConstraint(["ad_id"], ["ads.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_clicks_campaign_id", "clicks", ["campaign_id"], unique=False)
    op.create_index("ix_clicks_fbclid", "clicks", ["fbclid"], unique=False)

    op.create_table(
        "conversions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("click_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_name", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=True),
        sa.Column("phone", sa.Text(), nullable=True),
        sa.Column("value", sa.Numeric(12, 2), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.ForeignKeyConstraint(["click_id"], ["clicks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_conversions_click_id", "conversions", ["click_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_conversions_click_id", table_name="conversions")
    op.drop_table("conversions")
    op.drop_index("ix_clicks_fbclid", table_name="clicks")
    op.drop_index("ix_clicks_campaign_id", table_name="clicks")
    op.drop_table("clicks")

    op.alter_column(
        "campaigns",
        "status",
        existing_type=sa.Text(),
        server_default=sa.text("'draft'"),
    )
    op.drop_column("campaigns", "budget")

    op.drop_column("clients", "page_id")
    op.drop_column("clients", "pixel_id")
    op.drop_column("clients", "website_url")
