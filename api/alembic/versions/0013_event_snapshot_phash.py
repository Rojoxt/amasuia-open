"""0013: events.snapshot_phash — dedup por escena (T65).

Revision ID: 0013_event_snapshot_phash
Revises: 0012_media_jobs
"""

import sqlalchemy as sa

from alembic import op

revision = "0013_event_snapshot_phash"
down_revision = "0012_media_jobs"
branch_labels = None
depends_on = None


def _has_column(name: str) -> bool:
    # 0001 crea el esquema con create_all(modelos actuales) — en una
    # DB fresca la columna puede existir ya. Idempotente por diseño.
    cols = [c["name"] for c in sa.inspect(op.get_bind()).get_columns("events")]
    return name in cols


def _has_index(name: str) -> bool:
    idx = [i["name"] for i in sa.inspect(op.get_bind()).get_indexes("events")]
    return name in idx


def upgrade() -> None:
    if not _has_column("snapshot_phash"):
        op.add_column(
            "events", sa.Column("snapshot_phash", sa.String(16), nullable=True)
        )
    if not _has_index("ix_events_snapshot_phash"):
        op.create_index(
            "ix_events_snapshot_phash", "events", ["snapshot_phash"]
        )


def downgrade() -> None:
    if _has_index("ix_events_snapshot_phash"):
        op.drop_index("ix_events_snapshot_phash", table_name="events")
    if _has_column("snapshot_phash"):
        op.drop_column("events", "snapshot_phash")
