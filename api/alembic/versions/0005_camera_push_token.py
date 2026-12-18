"""0005: cameras.push_token_hash — tier zero-edge (R18).

Token por cámara para el endpoint /ingest/push/ directo, sin agente.
El X-Ingest-Key global sigue vigente como fallback.

Revision ID: 0005_camera_push_token
Revises: 0004_site_municipal_opt_in_at
"""

import sqlalchemy as sa

from alembic import op

revision = "0005_camera_push_token"
down_revision = "0004_site_municipal_opt_in_at"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("cameras")}
    if "push_token_hash" not in cols:
        op.add_column(
            "cameras",
            sa.Column("push_token_hash", sa.String(64), nullable=True),
        )


def downgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("cameras")}
    if "push_token_hash" in cols:
        op.drop_column("cameras", "push_token_hash")
