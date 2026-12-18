"""0019: events.media_missing_at — consistencia DB↔storage.

El sweep T63 marca cuándo detectó una key referenciada sin objeto en
ningún backend (volumen Docker destruido antes del backfill S3, fallo
de subida). Distinto de media_purged_at (retención intencional): la
marca es diagnóstico honesto — la API puede distinguir "evidencia
eliminada por política" de "evidencia referenciada pero ausente".

Revision ID: 0019_media_missing
Revises: 0018_evidence_anchor_scope
"""

import sqlalchemy as sa

from alembic import op

revision = "0019_media_missing"
down_revision = "0018_evidence_anchor_scope"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("events")}
    if "media_missing_at" not in cols:
        op.add_column(
            "events",
            sa.Column("media_missing_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    op.drop_column("events", "media_missing_at")
