"""0027: mensajes entrantes de canales externos (T92/T96).

external_inbounds: evidencia/denuncia por WhatsApp/SMS vía
comms-gateway — fila auditable por mensaje, idempotente por
event_id del gateway.

Idempotente.

Revision ID: 0027_external_inbound
Revises: 0026_e2e_evidence
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0027_external_inbound"
down_revision = "0026_e2e_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "external_inbounds" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "external_inbounds",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now()
        ),
        sa.Column("event_id", sa.String(128), nullable=False),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("provider", sa.String(24), nullable=False),
        sa.Column("profile_key", sa.String(64), nullable=False),
        sa.Column("sender_phone", sa.String(30), nullable=False),
        sa.Column("sender_name", sa.String(200)),
        sa.Column("content_type", sa.String(16), nullable=False),
        sa.Column("text", sa.Text()),
        sa.Column("media_url", sa.Text()),
        sa.Column("media_mime", sa.String(64)),
        sa.Column("media_filename", sa.String(255)),
        sa.Column("user_id", sa.String(128)),
        sa.Column("site_id", sa.BigInteger(), sa.ForeignKey("sites.id")),
        sa.Column("incident_id", sa.BigInteger(), sa.ForeignKey("incidents.id")),
        sa.Column("event_db_id", sa.BigInteger(), sa.ForeignKey("events.id")),
        sa.Column("status", sa.String(16), server_default="received"),
        sa.Column("detail", postgresql.JSONB()),
        sa.UniqueConstraint("event_id", name="uq_external_inbounds_event_id"),
    )
    op.create_index("ix_external_inbounds_event_id", "external_inbounds", ["event_id"])
    op.create_index(
        "ix_external_inbounds_sender_phone", "external_inbounds", ["sender_phone"]
    )
    op.create_index(
        "ix_external_inbounds_created_at", "external_inbounds", ["created_at"]
    )


def downgrade() -> None:
    op.drop_table("external_inbounds")
