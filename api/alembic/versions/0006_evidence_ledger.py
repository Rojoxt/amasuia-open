"""0006: events — ledger de evidencia (T33/R31).

- signature_ed25519: firma del edge sobre el content-hash canónico
- snapshot_sha256: sha256 del snapshot_b64 recibido (permite
  recalcular el content-hash sin guardar el binario en la tabla)
- chain_hash / prev_chain_hash: hash-chain por sitio — alterar un
  evento antiguo rompe todos los enlaces siguientes.

Revision ID: 0006_evidence_ledger
Revises: 0005_camera_push_token
"""

import sqlalchemy as sa

from alembic import op

revision = "0006_evidence_ledger"
down_revision = "0005_camera_push_token"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("events")}
    if "signature_ed25519" not in cols:
        op.add_column(
            "events",
            sa.Column("signature_ed25519", sa.String(128), nullable=True),
        )
        op.add_column(
            "events",
            sa.Column("snapshot_sha256", sa.String(64), nullable=True),
        )
        op.add_column(
            "events", sa.Column("chain_hash", sa.String(64), nullable=True)
        )
        op.add_column(
            "events",
            sa.Column("prev_chain_hash", sa.String(64), nullable=True),
        )
        op.create_index("ix_events_chain_hash", "events", ["chain_hash"])


def downgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("events")}
    if "signature_ed25519" in cols:
        op.drop_index("ix_events_chain_hash", table_name="events")
        op.drop_column("events", "prev_chain_hash")
        op.drop_column("events", "chain_hash")
        op.drop_column("events", "snapshot_sha256")
        op.drop_column("events", "signature_ed25519")
