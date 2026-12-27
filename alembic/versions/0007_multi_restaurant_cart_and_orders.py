"""Add restaurant metadata to cart_items and order_items for multi-restaurant orders

Revision ID: 0007_multi_restaurant_cart
Revises: 0006_user_food_preferences
Create Date: 2026-12-27 20:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0007_multi_restaurant_cart"
down_revision: Union[str, Sequence[str], None] = "0006_user_food_preferences"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "cart_items",
        sa.Column("restaurant_id", sa.String(length=32), nullable=True),
    )
    op.create_index(
        "ix_cart_items_restaurant_id",
        "cart_items",
        ["restaurant_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_cart_items_restaurant_id_restaurants",
        "cart_items",
        "restaurants",
        ["restaurant_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column(
        "order_items",
        sa.Column("restaurant_id", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "order_items",
        sa.Column("restaurant_name", sa.String(length=255), nullable=True),
    )
    op.create_index(
        "ix_order_items_restaurant_id",
        "order_items",
        ["restaurant_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_order_items_restaurant_id_restaurants",
        "order_items",
        "restaurants",
        ["restaurant_id"],
        ["id"],
        ondelete="SET NULL",
    )

    # Non-destructive backfill for any existing cart/order rows
    op.execute(
        """
        UPDATE cart_items ci
        SET restaurant_id = d.restaurant_id
        FROM dishes d
        WHERE ci.dish_id = d.id AND ci.restaurant_id IS NULL
        """
    )
    op.execute(
        """
        UPDATE order_items oi
        SET restaurant_id = d.restaurant_id,
            restaurant_name = r.name
        FROM dishes d
        JOIN restaurants r ON r.id = d.restaurant_id
        WHERE oi.dish_id = d.id
          AND (oi.restaurant_id IS NULL OR oi.restaurant_name IS NULL)
        """
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_order_items_restaurant_id_restaurants",
        "order_items",
        type_="foreignkey",
    )
    op.drop_index("ix_order_items_restaurant_id", table_name="order_items")
    op.drop_column("order_items", "restaurant_name")
    op.drop_column("order_items", "restaurant_id")

    op.drop_constraint(
        "fk_cart_items_restaurant_id_restaurants",
        "cart_items",
        type_="foreignkey",
    )
    op.drop_index("ix_cart_items_restaurant_id", table_name="cart_items")
    op.drop_column("cart_items", "restaurant_id")
