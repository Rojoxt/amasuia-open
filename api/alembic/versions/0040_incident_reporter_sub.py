"""Identidad verificada de quien presenta un reporte ciudadano."""

import sqlalchemy as sa

from alembic import op

revision = "0040_incident_reporter_sub"
down_revision = "0039_assist_reports_default_on"
branch_labels = None
depends_on = None


def upgrade() -> None:
    schema = sa.inspect(op.get_bind())
    if "reporter_sub" not in {col["name"] for col in schema.get_columns("incidents")}:
        op.add_column(
            "incidents", sa.Column("reporter_sub", sa.String(128), nullable=True)
        )
    if "ix_incidents_reporter_sub" not in {
        index["name"] for index in schema.get_indexes("incidents")
    }:
        op.create_index("ix_incidents_reporter_sub", "incidents", ["reporter_sub"])


def downgrade() -> None:
    op.drop_index("ix_incidents_reporter_sub", table_name="incidents")
    op.drop_column("incidents", "reporter_sub")
