"""0042: e2e_devices — llaves E2E por dispositivo (spec E2E-MULTIDISPOSITIVO).

Cada navegador/equipo del ciudadano es un dispositivo con par X25519
propio. El servidor almacena solo pubkeys y metadatos (zero-access
intacto). El primer dispositivo nace active por sesión (bootstrap —
mismo nivel de confianza que el flujo evidence_pubkey actual); los
siguientes exigen endoso ECDH de un dispositivo activo, de modo que
una sesión comprometida no basta para registrar llaves nuevas.

Idempotente.

Revision ID: 0040_e2e_devices
Revises: 0041_reports_suspended_until
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0042_e2e_devices"
down_revision = "0041_reports_suspended_until"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "e2e_devices" in insp.get_table_names():
        return
    op.create_table(
        "e2e_devices",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_user_id", sa.String(128), nullable=False, index=True),
        sa.Column("pubkey", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False, server_default=""),
        sa.Column(
            "status", sa.String(20), nullable=False, server_default="pending_endorsement"
        ),
        sa.Column("nonce", sa.String(64), nullable=True),
        sa.Column("endorsement_challenge", JSONB, nullable=True),
        sa.Column("endorsed_by", sa.String(36), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_e2e_devices_owner", "e2e_devices", ["owner_user_id"])


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "e2e_devices" in insp.get_table_names():
        op.drop_table("e2e_devices")
