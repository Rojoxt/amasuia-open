"""0038: geo-azimuth en cameras (spec GEO-IA B1).

azimuth_deg/fov_deg/coverage_m/altitude_m — orientación y cobertura
para el matcher de tracking FOV-aware. Nullables: las cámaras
existentes arrancan sin orientación (matcher legacy).

Revision ID: 0038_camera_geo_azimuth
Revises: 0037_reporter_pubkey
"""

import sqlalchemy as sa

from alembic import op

revision = "0038_camera_geo_azimuth"
down_revision = "0037_reporter_pubkey"
branch_labels = None
depends_on = None

COLS = ("azimuth_deg", "fov_deg", "coverage_m", "altitude_m")


def _has_column(name: str) -> bool:
    # 0001 crea el esquema con create_all(modelos actuales) — en una
    # DB fresca la columna puede existir ya. Idempotente por diseño.
    cols = [c["name"] for c in sa.inspect(op.get_bind()).get_columns("cameras")]
    return name in cols


def upgrade() -> None:
    for col in COLS:
        if not _has_column(col):
            op.add_column("cameras", sa.Column(col, sa.Float, nullable=True))


def downgrade() -> None:
    for col in reversed(COLS):
        if _has_column(col):
            op.drop_column("cameras", col)
