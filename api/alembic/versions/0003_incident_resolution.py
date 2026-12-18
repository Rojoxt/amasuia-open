"""0003: incidents.resolved_at + resolution_note.

Revision ID: 0003_incident_resolution
Revises: 0002_contact_phone_device_tokens
"""

import sqlalchemy as sa

from alembic import op

revision = "0003_incident_resolution"
down_revision = "0002_contact_phone_device_tokens"
branch_labels = None
depends_on = None


def _cols() -> set:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns("incidents")}


def upgrade() -> None:
    cols = _cols()
    if "resolved_at" not in cols:
        op.add_column(
            "incidents",
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        )
    if "resolution_note" not in cols:
        op.add_column(
            "incidents",
            sa.Column("resolution_note", sa.String(500), nullable=True),
        )


def downgrade() -> None:
    cols = _cols()
    if "resolution_note" in cols:
        op.drop_column("incidents", "resolution_note")
    if "resolved_at" in cols:
        op.drop_column("incidents", "resolved_at")
