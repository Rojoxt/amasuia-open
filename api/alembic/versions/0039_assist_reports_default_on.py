"""0039: assist_reports nace activado por defecto (issue #206).

La ayuda vecinal (R41) deja de ser opt-in cámara por cámara: las
cámaras nuevas entran ayudando a la red vecinal y el owner las apaga
masivamente desde Configuración si no quiere. SIN backfill — las
cámaras existentes conservan su valor actual (opt-out ya expresado
o estado legacy); el owner las activa en masa desde la web.

Revision ID: 0039_assist_reports_default_on
Revises: 0038_camera_geo_azimuth
"""

import sqlalchemy as sa

from alembic import op

revision = "0039_assist_reports_default_on"
down_revision = "0038_camera_geo_azimuth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "cameras",
        "assist_reports",
        server_default=sa.text("true"),
        existing_type=sa.Boolean,
    )


def downgrade() -> None:
    op.alter_column(
        "cameras",
        "assist_reports",
        server_default=sa.text("false"),
        existing_type=sa.Boolean,
    )
