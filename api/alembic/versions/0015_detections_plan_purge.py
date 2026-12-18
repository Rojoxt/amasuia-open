"""0015: T61 detections normalizadas + Site.plan + Event.media_purged_at.

- detections: salida del job `detect` del worker (2ª pasada YOLO) —
  una fila por objeto, bbox normalizado [0..1] sobre la imagen original.
- sites.plan: plan de producto → días de retención de evidencia.
- events.media_purged_at: marca los binarios ya borrados por retención
  (la fila y su chain_hash quedan — la auditoría no se destruye).

Revision ID: 0015_detections_plan_purge
Revises: 0014_user_profiles
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0015_detections_plan_purge"
down_revision = "0014_user_profiles"
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    return name in sa.inspect(op.get_bind()).get_table_names()


def _has_column(table: str, col: str) -> bool:
    return col in {
        c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)
    }


def upgrade() -> None:
    if not _has_table("detections"):
        op.create_table(
            "detections",
            sa.Column("id", sa.BigInteger, primary_key=True),
            sa.Column(
                "event_id",
                sa.BigInteger,
                sa.ForeignKey("events.id"),
                nullable=False,
            ),
            sa.Column("model_version", sa.String(60), nullable=False),
            sa.Column("cls", sa.String(40), nullable=False),
            sa.Column("score", sa.Float, nullable=False),
            sa.Column("bbox", JSONB, nullable=False),
            sa.Column(
                "created_at", sa.DateTime(timezone=True),
                server_default=sa.func.now(),
            ),
        )
        op.create_index("ix_detections_event", "detections", ["event_id"])
        op.create_index("ix_detections_cls", "detections", ["cls"])
    if not _has_column("sites", "plan"):
        op.add_column(
            "sites",
            sa.Column(
                "plan", sa.String(20), server_default="vecino",
                nullable=False,
            ),
        )
    if not _has_column("events", "media_purged_at"):
        op.add_column(
            "events",
            sa.Column("media_purged_at", sa.DateTime(timezone=True)),
        )


def downgrade() -> None:
    if _has_table("detections"):
        op.drop_table("detections")
    if _has_column("sites", "plan"):
        op.drop_column("sites", "plan")
    if _has_column("events", "media_purged_at"):
        op.drop_column("events", "media_purged_at")
