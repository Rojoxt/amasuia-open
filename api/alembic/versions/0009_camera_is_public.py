"""0009: cameras.is_public — webcam comunitaria opt-in (T39/R37).

Revision ID: 0009_camera_is_public
Revises: 0008_evidence_deliveries
"""

import sqlalchemy as sa

from alembic import op

revision = "0009_camera_is_public"
down_revision = "0008_evidence_deliveries"
branch_labels = None
depends_on = None


def _has_column(name: str) -> bool:
    # 0001 crea el esquema con create_all(modelos actuales) — en una
    # DB fresca la columna puede existir ya. Idempotente por diseño.
    cols = [c["name"] for c in sa.inspect(op.get_bind()).get_columns("cameras")]
    return name in cols


def upgrade() -> None:
    if not _has_column("is_public"):
        op.add_column(
            "cameras",
            sa.Column(
                "is_public", sa.Boolean(), server_default="false", nullable=False
            ),
        )


def downgrade() -> None:
    if _has_column("is_public"):
        op.drop_column("cameras", "is_public")
