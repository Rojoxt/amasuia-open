"""0021: índices en incidents.opened_at / resolved_at (T76/L31).

/dashboard/stats/ filtra por ambas columnas en cada request; sin índice
era el endpoint más lento de la simulación 5k (449 ms idle). Idempotente.

Revision ID: 0021_incident_time_indexes
Revises: 0020_tracking_engine
"""

import sqlalchemy as sa

from alembic import op

revision = "0021_incident_time_indexes"
down_revision = "0020_tracking_engine"
branch_labels = None
depends_on = None


def upgrade() -> None:
    existing = {
        ix["name"] for ix in sa.inspect(op.get_bind()).get_indexes("incidents")
    }
    if "ix_incidents_opened_at" not in existing:
        op.create_index("ix_incidents_opened_at", "incidents", ["opened_at"])
    if "ix_incidents_resolved_at" not in existing:
        op.create_index("ix_incidents_resolved_at", "incidents", ["resolved_at"])


def downgrade() -> None:
    op.drop_index("ix_incidents_resolved_at", table_name="incidents")
    op.drop_index("ix_incidents_opened_at", table_name="incidents")
