"""0026: cifrado E2E de evidencia (T34).

- sites.evidence_pubkey: X25519 del ciudadano (64 hex) — el edge
  cifra snapshot/clip para esa clave; la nube solo ve ciphertext.
- user_profiles.pubkey: pubkey X25519 de cualquier usuario (en
  particular la autoridad que recibirá acceso por grant).
- events.enc_scheme + events.wrapped_keys: esquema ("e2e-v1") y
  content-key envuelta por destinatario {label: hex}.
- access_grants: entrega de una content-key re-envuelta a un
  grantee concreto — el ciudadano la produce client-side; la API
  solo guarda el blob (nunca la clave en claro).

Idempotente.

Revision ID: 0026_e2e_evidence
Revises: 0025_geo_catalog
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0026_e2e_evidence"
down_revision = "0025_geo_catalog"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = sa.inspect(op.get_bind()).get_table_names()
    cols_sites = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("sites")}
    cols_events = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("events")}
    cols_up = {
        c["name"] for c in sa.inspect(op.get_bind()).get_columns("user_profiles")
    }

    if "evidence_pubkey" not in cols_sites:
        op.add_column("sites", sa.Column("evidence_pubkey", sa.String(64)))
    if "pubkey" not in cols_up:
        op.add_column("user_profiles", sa.Column("pubkey", sa.String(64)))
    if "enc_scheme" not in cols_events:
        op.add_column("events", sa.Column("enc_scheme", sa.String(32)))
    if "wrapped_keys" not in cols_events:
        op.add_column("events", sa.Column("wrapped_keys", postgresql.JSONB))

    if "access_grants" not in tables:
        op.create_table(
            "access_grants",
            sa.Column("id", sa.BigInteger, primary_key=True),
            sa.Column(
                "incident_id",
                sa.BigInteger,
                sa.ForeignKey("incidents.id"),
                index=True,
                nullable=False,
            ),
            sa.Column(
                "event_id",
                sa.BigInteger,
                sa.ForeignKey("events.id"),
                index=True,
                nullable=False,
            ),
            # Destinatario (sub de identity-service) y content-key
            # envuelta con SU pubkey — solo él la desenvuelve.
            sa.Column("grantee_sub", sa.String(128), index=True, nullable=False),
            sa.Column("wrapped_key", sa.Text, nullable=False),
            sa.Column("created_by", sa.String(128), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
            ),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint(
                "event_id", "grantee_sub", name="uq_grant_event_grantee"
            ),
        )


def downgrade() -> None:
    op.drop_table("access_grants")
    op.drop_column("events", "wrapped_keys")
    op.drop_column("events", "enc_scheme")
    op.drop_column("user_profiles", "pubkey")
    op.drop_column("sites", "evidence_pubkey")
