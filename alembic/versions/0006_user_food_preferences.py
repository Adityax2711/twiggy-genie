"""Add preferred_cuisines and spice_preference to user_profiles

Revision ID: 0006_user_food_preferences
Revises: 0005_phone_otp_auth
Create Date: 2026-12-27 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0006_user_food_preferences"
down_revision: Union[str, Sequence[str], None] = "0005_phone_otp_auth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_profiles",
        sa.Column(
            "preferred_cuisines",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "user_profiles",
        sa.Column("spice_preference", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("user_profiles", "spice_preference")
    op.drop_column("user_profiles", "preferred_cuisines")
