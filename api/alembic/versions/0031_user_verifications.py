"""0031: verificación de usuarios y suspensión (T99/R42-R43).

- user_profiles.phone_verified_at: teléfono confirmado por OTP.
- user_profiles.status: active|suspended (suspensión local de dominio).
- user_verifications: cola de verificaciones phone/document con
  revisión humana y audit trail.

Idempotente.

Revision ID: 0031_user_verifications
Revises: 0030_evidence_requests
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0031_user_verifications"
down_revision = "0030_evidence_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    cols = {c["name"] for c in sa.inspect(bind).get_columns("user_profiles")}
    if "phone_verified_at" not in cols:
        op.add_column(
            "user_profiles",
            sa.Column("phone_verified_at", sa.DateTime(timezone=True), nullable=True),
        )
    if "status" not in cols:
        op.add_column(
            "user_profiles",
            sa.Column(
                "status",
                sa.String(16),
                nullable=False,
                server_default="active",
            ),
        )
        op.create_index("ix_user_profiles_status", "user_profiles", ["status"])

    existing = sa.inspect(bind).get_table_names()
    if "user_verifications" not in existing:
        op.create_table(
            "user_verifications",
            sa.Column("id", sa.BigInteger(), primary_key=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column("user_sub", sa.String(128), nullable=False),
            sa.Column("kind", sa.String(16), nullable=False),
            sa.Column(
                "status", sa.String(16), nullable=False, server_default="pending"
            ),
            sa.Column("payload", postgresql.JSONB(), nullable=True),
            sa.Column("document_key", sa.String(300), nullable=True),
            sa.Column(
                "requested_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("reviewed_by", sa.String(128), nullable=True),
            sa.Column("review_note", sa.String(500), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index(
            "ix_user_verifications_user_sub", "user_verifications", ["user_sub"]
        )
        op.create_index(
            "ix_user_verifications_status", "user_verifications", ["status"]
        )
        op.create_index(
            "ix_user_verifications_created_at", "user_verifications", ["created_at"]
        )


def downgrade() -> None:
    bind = op.get_bind()
    if "user_verifications" in sa.inspect(bind).get_table_names():
        op.drop_table("user_verifications")
    cols = {c["name"] for c in sa.inspect(bind).get_columns("user_profiles")}
    if "status" in cols:
        op.drop_index("ix_user_profiles_status", table_name="user_profiles")
        op.drop_column("user_profiles", "status")
    if "phone_verified_at" in cols:
        op.drop_column("user_profiles", "phone_verified_at")
