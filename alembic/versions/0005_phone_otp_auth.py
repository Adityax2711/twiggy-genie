"""Add phone_number/is_phone_verified to users and create otp_codes table

Revision ID: 0005_phone_otp_auth
Revises: 0004_conversations
Create Date: 2026-12-26 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0005_phone_otp_auth"
down_revision: Union[str, Sequence[str], None] = "0004_conversations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Safely alter existing users table without deleting any records.
    op.alter_column("users", "email", existing_type=sa.String(length=255), nullable=True)
    op.alter_column(
        "users", "password_hash", existing_type=sa.String(length=255), nullable=True
    )
    op.add_column("users", sa.Column("phone_number", sa.String(length=20), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "is_phone_verified",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.create_index(op.f("ix_users_phone_number"), "users", ["phone_number"], unique=True)

    op.create_table(
        "otp_codes",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("phone_number", sa.String(length=20), nullable=False),
        sa.Column("code_hash", sa.String(length=255), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "attempt_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "is_consumed",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_otp_codes_phone_number"), "otp_codes", ["phone_number"], unique=False)
    op.create_index(op.f("ix_otp_codes_expires_at"), "otp_codes", ["expires_at"], unique=False)
    op.create_index(op.f("ix_otp_codes_is_consumed"), "otp_codes", ["is_consumed"], unique=False)
    op.create_index(op.f("ix_otp_codes_created_at"), "otp_codes", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_otp_codes_created_at"), table_name="otp_codes")
    op.drop_index(op.f("ix_otp_codes_is_consumed"), table_name="otp_codes")
    op.drop_index(op.f("ix_otp_codes_expires_at"), table_name="otp_codes")
    op.drop_index(op.f("ix_otp_codes_phone_number"), table_name="otp_codes")
    op.drop_table("otp_codes")

    op.drop_index(op.f("ix_users_phone_number"), table_name="users")
    op.drop_column("users", "is_phone_verified")
    op.drop_column("users", "phone_number")
    op.alter_column(
        "users", "password_hash", existing_type=sa.String(length=255), nullable=False
    )
    op.alter_column("users", "email", existing_type=sa.String(length=255), nullable=False)
