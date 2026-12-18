"""0010: evidence_deliveries.incident_id nullable — deliveries "live".

Revision ID: 0010_delivery_live_nullable
Revises: 0009_camera_is_public
"""

import sqlalchemy as sa

from alembic import op

revision = "0010_delivery_live_nullable"
down_revision = "0009_camera_is_public"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "evidence_deliveries",
        "incident_id",
        existing_type=sa.BigInteger(),
        nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "evidence_deliveries",
        "incident_id",
        existing_type=sa.BigInteger(),
        nullable=False,
    )
