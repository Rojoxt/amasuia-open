"""0023: events.appearance — color dominante por detección (T79).

JSONB [{class,color}] — color dominante del bbox de cada objeto,
señal débil de apariencia para el matcher de tracking federado.
Idempotente.

Revision ID: 0023_event_appearance
Revises: 0022_user_profile_email
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0023_event_appearance"
down_revision = "0022_user_profile_email"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("events")}
    if "appearance" not in cols:
        op.add_column(
            "events", sa.Column("appearance", postgresql.JSONB(), nullable=True)
        )


def downgrade() -> None:
    op.drop_column("events", "appearance")
