"""0014: user_profiles — perfil editable (nombre visible, teléfono).

Revision ID: 0014_user_profiles
Revises: 0013_event_snapshot_phash
"""

import sqlalchemy as sa

from alembic import op

revision = "0014_user_profiles"
down_revision = "0013_event_snapshot_phash"
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    return name in sa.inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    if not _has_table("user_profiles"):
        op.create_table(
            "user_profiles",
            sa.Column("id", sa.BigInteger, primary_key=True),
            sa.Column("sub", sa.String(128), nullable=False, unique=True),
            sa.Column("display_name", sa.String(200)),
            sa.Column("phone", sa.String(30)),
            sa.Column(
                "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()
            ),
        )
        op.create_index("ix_user_profiles_sub", "user_profiles", ["sub"])


def downgrade() -> None:
    if _has_table("user_profiles"):
        op.drop_table("user_profiles")
