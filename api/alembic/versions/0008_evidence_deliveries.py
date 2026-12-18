"""0008: evidence_deliveries — entrega controlada de evidencia (T35/T38).

Enlaces firmados a snapshots/clips/PDF con TTL, conteo de descargas
y revocación. El token en claro nunca se guarda — solo su sha256.

Revision ID: 0008_evidence_deliveries
Revises: 0007_contact_requests
"""

import sqlalchemy as sa

from alembic import op

revision = "0008_evidence_deliveries"
down_revision = "0007_contact_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = sa.inspect(op.get_bind()).get_table_names()
    if "evidence_deliveries" in tables:
        return
    op.create_table(
        "evidence_deliveries",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column(
            "incident_id",
            sa.BigInteger,
            sa.ForeignKey("incidents.id"),
            nullable=False,
        ),
        sa.Column("event_id", sa.BigInteger, sa.ForeignKey("events.id")),
        sa.Column("kind", sa.String(15), nullable=False),
        sa.Column("storage_key", sa.String(300), nullable=False),
        sa.Column("media_type", sa.String(60), nullable=False),
        sa.Column("folio", sa.String(64), nullable=True),
        sa.Column("issued_by", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("downloads", sa.Integer, nullable=False, server_default="0"),
        sa.Column("first_download_at", sa.DateTime(timezone=True)),
        sa.Column("last_download_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_evidence_deliveries_token_hash",
        "evidence_deliveries",
        ["token_hash"],
        unique=True,
    )
    op.create_index(
        "ix_evidence_deliveries_incident_id",
        "evidence_deliveries",
        ["incident_id"],
    )


def downgrade() -> None:
    tables = sa.inspect(op.get_bind()).get_table_names()
    if "evidence_deliveries" in tables:
        op.drop_index(
            "ix_evidence_deliveries_incident_id",
            table_name="evidence_deliveries",
        )
        op.drop_index(
            "ix_evidence_deliveries_token_hash",
            table_name="evidence_deliveries",
        )
        op.drop_table("evidence_deliveries")
