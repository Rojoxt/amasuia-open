"""0012: media_jobs — cola persistente de procesamiento de media (T60).

Revision ID: 0012_media_jobs
Revises: 0011_contact_user_sub
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0012_media_jobs"
down_revision = "0011_contact_user_sub"
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    # 0001 crea el esquema con create_all(modelos actuales) — en una
    # DB fresca la tabla puede existir ya. Idempotente por diseño.
    return sa.inspect(op.get_bind()).has_table(name)


def upgrade() -> None:
    if _has_table("media_jobs"):
        return
    op.create_table(
        "media_jobs",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column(
            "event_id",
            sa.BigInteger,
            sa.ForeignKey("events.id"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(20), nullable=False, server_default="probe"),
        sa.Column(
            "model_version", sa.String(40), nullable=False, server_default="-"
        ),
        sa.Column(
            "status", sa.String(12), nullable=False, server_default="queued"
        ),
        sa.Column("result", JSONB, nullable=True),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_error", sa.String(500), nullable=True),
        sa.Column(
            "queued_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "event_id", "kind", "model_version", name="uq_media_job"
        ),
    )
    op.create_index("ix_media_jobs_event_id", "media_jobs", ["event_id"])
    op.create_index("ix_media_jobs_status", "media_jobs", ["status"])


def downgrade() -> None:
    if _has_table("media_jobs"):
        op.drop_table("media_jobs")
