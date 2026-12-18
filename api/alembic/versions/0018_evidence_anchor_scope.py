"""0018: ledger endurecido — pubkey pinneada, signature_valid y
anclas de cadena.

- agents.evidence_pubkey: la pubkey del edge se fija en el primer
  heartbeat y queda inmutable; `caps.evidence_pubkey` queda como
  valor reportado, no como fuente de verdad.
- events.signature_valid: verificación Ed25519 al ingerir, no lazy.
- chain_anchors: el worker firma el chain head por sitio cada ciclo
  — ancla exportable que el ciudadano conserva fuera del sistema.

Revision ID: 0018_evidence_anchor_scope
Revises: 0017_incident_priority_stats
"""

import sqlalchemy as sa

from alembic import op

revision = "0018_evidence_anchor_scope"
down_revision = "0017_incident_priority_stats"
branch_labels = None
depends_on = None


def _cols(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    ag_cols = _cols("agents")
    if "evidence_pubkey" not in ag_cols:
        op.add_column("agents", sa.Column("evidence_pubkey", sa.String(64)))
        # Backfill desde caps: la primera pubkey conocida queda pinneada
        op.execute(
            "UPDATE agents SET evidence_pubkey = caps->>'evidence_pubkey' "
            "WHERE caps ? 'evidence_pubkey'"
        )
    ev_cols = _cols("events")
    if "signature_valid" not in ev_cols:
        op.add_column("events", sa.Column("signature_valid", sa.Boolean))
    tables = sa.inspect(op.get_bind()).get_table_names()
    if "chain_anchors" not in tables:
        op.create_table(
            "chain_anchors",
            sa.Column("id", sa.BigInteger, primary_key=True),
            sa.Column(
                "site_id",
                sa.BigInteger,
                sa.ForeignKey("sites.id"),
                index=True,
                nullable=False,
            ),
            sa.Column("head_event_id", sa.BigInteger, nullable=False),
            sa.Column("chain_head", sa.String(64), nullable=False),
            sa.Column("events_count", sa.Integer, nullable=False),
            sa.Column(
                "anchored_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column("signature", sa.String(128), nullable=False),
        )


def downgrade() -> None:
    op.drop_table("chain_anchors")
    op.drop_column("events", "signature_valid")
    op.drop_column("agents", "evidence_pubkey")
