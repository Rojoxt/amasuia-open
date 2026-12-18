"""0022: user_profiles.email — fallback de email fuera del JWT.

Los JWT de identity-service no siempre traen claim `email` (citizens);
como /public/auth/login/ sí ve el email en claro, se persiste aquí y
/me/profile/ lo usa de fallback. Idempotente.

Revision ID: 0022_user_profile_email
Revises: 0021_incident_time_indexes
"""

import sqlalchemy as sa

from alembic import op

revision = "0022_user_profile_email"
down_revision = "0021_incident_time_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("user_profiles")}
    if "email" not in cols:
        op.add_column(
            "user_profiles",
            sa.Column("email", sa.String(254), nullable=True),
        )


def downgrade() -> None:
    op.drop_column("user_profiles", "email")
