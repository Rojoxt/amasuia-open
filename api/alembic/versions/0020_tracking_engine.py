"""0020: motor de tracking — estado derivado en la sesión y enlace
del punto al evento que lo originó.

- tracking_sessions: last_cam_id/last_point_ts/last_geom (última
  posición confirmada), speed_mps/mode (radio de búsqueda dinámico),
  suggested_cams (handoff federado a la próxima cámara probable).
- track_points: event_id (cada avistamiento enlaza al evento del
  ledger — la ruta es evidencia verificable) y auto (matcher vs.
  anotación del operador).

Revision ID: 0020_tracking_engine
Revises: 0019_media_missing
"""

import sqlalchemy as sa
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0020_tracking_engine"
down_revision = "0019_media_missing"
branch_labels = None
depends_on = None


def _has(table: str, column: str) -> bool:
    cols = {
        c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)
    }
    return column in cols


def _has_fk(table: str, name: str) -> bool:
    fks = {
        f["name"]
        for f in sa.inspect(op.get_bind()).get_foreign_keys(table)
    }
    return name in fks


def _has_ix(table: str, name: str) -> bool:
    ixs = {
        i["name"] for i in sa.inspect(op.get_bind()).get_indexes(table)
    }
    return name in ixs


def upgrade() -> None:
    # 0001 crea el esquema con create_all(modelos actuales) — en una
    # instalación limpia estas columnas ya existen; todo es idempotente.
    if not _has("tracking_sessions", "last_cam_id"):
        op.add_column(
            "tracking_sessions",
            sa.Column("last_cam_id", sa.BigInteger(), nullable=True),
        )
    if not _has("tracking_sessions", "last_point_ts"):
        op.add_column(
            "tracking_sessions",
            sa.Column("last_point_ts", sa.DateTime(timezone=True), nullable=True),
        )
    if not _has("tracking_sessions", "last_geom"):
        op.add_column(
            "tracking_sessions",
            sa.Column("last_geom", Geometry("POINT", srid=4326), nullable=True),
        )
    if not _has("tracking_sessions", "speed_mps"):
        op.add_column(
            "tracking_sessions", sa.Column("speed_mps", sa.Float(), nullable=True)
        )
    if not _has("tracking_sessions", "mode"):
        op.add_column(
            "tracking_sessions", sa.Column("mode", sa.String(10), nullable=True)
        )
    if not _has("tracking_sessions", "suggested_cams"):
        op.add_column(
            "tracking_sessions",
            sa.Column("suggested_cams", postgresql.JSONB(), nullable=True),
        )
    if not _has_fk("tracking_sessions", "fk_ts_last_cam"):
        op.create_foreign_key(
            "fk_ts_last_cam",
            "tracking_sessions",
            "cameras",
            ["last_cam_id"],
            ["id"],
        )
    if not _has("track_points", "event_id"):
        op.add_column(
            "track_points", sa.Column("event_id", sa.BigInteger(), nullable=True)
        )
    if not _has_fk("track_points", "fk_tp_event"):
        op.create_foreign_key(
            "fk_tp_event", "track_points", "events", ["event_id"], ["id"]
        )
    if not _has_ix("track_points", "ix_track_points_event_id"):
        op.create_index("ix_track_points_event_id", "track_points", ["event_id"])
    if not _has("track_points", "auto"):
        op.add_column(
            "track_points",
            sa.Column(
                "auto", sa.Boolean(), server_default=sa.true(), nullable=False
            ),
        )


def downgrade() -> None:
    op.drop_column("track_points", "auto")
    op.drop_index("ix_track_points_event_id", table_name="track_points")
    op.drop_constraint("fk_tp_event", "track_points", type_="foreignkey")
    op.drop_column("track_points", "event_id")
    op.drop_constraint("fk_ts_last_cam", "tracking_sessions", type_="foreignkey")
    op.drop_column("tracking_sessions", "suggested_cams")
    op.drop_column("tracking_sessions", "mode")
    op.drop_column("tracking_sessions", "speed_mps")
    op.drop_column("tracking_sessions", "last_geom")
    op.drop_column("tracking_sessions", "last_point_ts")
    op.drop_column("tracking_sessions", "last_cam_id")
