"""Suspensión temporal de creación de reportes ciudadanos."""

import sqlalchemy as sa

from alembic import op

revision = "0041_reports_suspended_until"
down_revision = "0040_incident_reporter_sub"
branch_labels = None
depends_on = None


def upgrade() -> None:
    schema = sa.inspect(op.get_bind())
    if "reports_suspended_until" not in {
        col["name"] for col in schema.get_columns("user_profiles")
    }:
        op.add_column(
            "user_profiles",
            sa.Column(
                "reports_suspended_until", sa.DateTime(timezone=True), nullable=True
            ),
        )


def downgrade() -> None:
    op.drop_column("user_profiles", "reports_suspended_until")
