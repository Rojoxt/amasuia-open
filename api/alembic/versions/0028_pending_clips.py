"""0028: cola de clips sin evento enlazado.

pending_clips: el edge sube el clip en cuanto lo captura — el
evento puede tardar minutos en el buffer. Se enlaza por
(camera_id, ts) cuando el evento llega al ingest.

Idempotente.

Revision ID: 0028_pending_clips
Revises: 0027_external_inbound
"""

import sqlalchemy as sa

from alembic import op

revision = "0028_pending_clips"
down_revision = "0027_external_inbound"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "pending_clips" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "pending_clips",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.Column(
            "camera_id", sa.BigInteger(), sa.ForeignKey("cameras.id"), nullable=False
        ),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("clip_key", sa.String(300), nullable=False),
        sa.Column("enc_scheme", sa.String(20)),
    )
    op.create_index("ix_pending_clips_camera_id", "pending_clips", ["camera_id"])
    op.create_index("ix_pending_clips_ts", "pending_clips", ["ts"])


def downgrade() -> None:
    op.drop_table("pending_clips")
