"""0024: staff_districts — jurisdicción de autoridad por BD.

El JWT de identity-service no emite `districts`: sin esta tabla todo
usuario police tenía scope vacío (fail closed) y no veía ni cámaras ni
incidentes. Se asigna via /vigilancia/staff/scopes/ (admin plataforma).
Idempotente.

Revision ID: 0024_staff_districts
Revises: 0023_event_appearance
"""

import sqlalchemy as sa

from alembic import op

revision = "0024_staff_districts"
down_revision = "0023_event_appearance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "staff_districts" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            "staff_districts",
            sa.Column("id", sa.BigInteger(), primary_key=True),
            sa.Column("user_sub", sa.String(64), nullable=False),
            sa.Column("district_code", sa.String(6), nullable=False),
            sa.Column("granted_by", sa.String(64), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
            ),
            sa.UniqueConstraint("user_sub", "district_code", name="uq_staff_district"),
        )
        op.create_index("ix_staff_districts_user_sub", "staff_districts", ["user_sub"])
        op.create_index(
            "ix_staff_districts_district_code", "staff_districts", ["district_code"]
        )


def downgrade() -> None:
    op.drop_table("staff_districts")
