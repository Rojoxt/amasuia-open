"""0037: reporter_pubkey en evidence_requests (R51 E2E al reporter).

Los matches retro deben cifrarse para el REPORTER (regla 13 del spec:
la evidencia es del caso, no del hardware que la capturó). Se captura
la pubkey X25519 del perfil del reporter al crear la solicitud y el
edge la recibe en su pull para sellar los matches — el dueño de la
cámara y la nube siguen sin poder descifrar.

Idempotente.

Revision ID: 0037_reporter_pubkey
Revises: 0036_retro_evidence_search
"""

import sqlalchemy as sa

from alembic import op

revision = "0037_reporter_pubkey"
down_revision = "0036_retro_evidence_search"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("evidence_requests")}
    if "reporter_pubkey" not in cols:
        op.add_column(
            "evidence_requests",
            sa.Column("reporter_pubkey", sa.String(64), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("evidence_requests")}
    if "reporter_pubkey" in cols:
        op.drop_column("evidence_requests", "reporter_pubkey")
