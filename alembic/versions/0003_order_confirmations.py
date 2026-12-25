"""Create order_confirmations table for MCP two-phase order confirmation

Revision ID: 0003_order_confirmations
Revises: 0002_commerce_tables
Create Date: 2026-12-25 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003_order_confirmations"
down_revision: Union[str, Sequence[str], None] = "0002_commerce_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "order_confirmations",
        sa.Column("id", sa.String(length=96), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("restaurant_id", sa.String(length=32), nullable=False),
        sa.Column(
            "cart_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("calculated_total", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "is_used",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["restaurant_id"], ["restaurants.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_order_confirmations_user_id"),
        "order_confirmations",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_order_confirmations_restaurant_id"),
        "order_confirmations",
        ["restaurant_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_order_confirmations_expires_at"),
        "order_confirmations",
        ["expires_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_order_confirmations_is_used"),
        "order_confirmations",
        ["is_used"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_order_confirmations_is_used"), table_name="order_confirmations"
    )
    op.drop_index(
        op.f("ix_order_confirmations_expires_at"), table_name="order_confirmations"
    )
    op.drop_index(
        op.f("ix_order_confirmations_restaurant_id"), table_name="order_confirmations"
    )
    op.drop_index(
        op.f("ix_order_confirmations_user_id"), table_name="order_confirmations"
    )
    op.drop_table("order_confirmations")
