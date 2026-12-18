"""0016: device_tokens + last_seen_at/disabled_at.

La tabla existe desde 0002 (el endpoint /devices/ y la app ya la
usan). Faltaban las columnas para el ciclo de vida del token:
- last_seen_at: último re-registro desde la app (diagnóstico).
- disabled_at: Expo reportó DeviceNotRegistered → el dispatch lo
  salta hasta que la app re-registre el token.

Revision ID: 0016_device_tokens
Revises: 0015_detections_plan_purge
"""

import sqlalchemy as sa

from alembic import op

revision = "0016_device_tokens"
down_revision = "0015_detections_plan_purge"
branch_labels = None
depends_on = None


def _cols(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    cols = _cols("device_tokens")
    if "last_seen_at" not in cols:
        op.add_column(
            "device_tokens",
            sa.Column("last_seen_at", sa.DateTime(timezone=True)),
        )
    if "disabled_at" not in cols:
        op.add_column(
            "device_tokens",
            sa.Column("disabled_at", sa.DateTime(timezone=True)),
        )


def downgrade() -> None:
    op.drop_column("device_tokens", "disabled_at")
    op.drop_column("device_tokens", "last_seen_at")
