"""0032: portal de instaladores (T24).

- installer_profiles: técnico certificado (sub, negocio, geo servicio).
- installer_sites: vínculo instalador↔sitio (único por sitio).
- commission_entries: ledger residual por (instalador, sitio, período).

Idempotente.

Revision ID: 0032_installers
Revises: 0031_user_verifications
"""

import sqlalchemy as sa
from geoalchemy2 import Geometry

from alembic import op

revision = "0032_installers"
down_revision = "0031_user_verifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    existing = sa.inspect(bind).get_table_names()

    if "installer_profiles" not in existing:
        op.create_table(
            "installer_profiles",
            sa.Column("id", sa.BigInteger(), primary_key=True),
            sa.Column("sub", sa.String(128), nullable=False),
            sa.Column("business_name", sa.String(200), nullable=False),
            sa.Column("phone", sa.String(30), nullable=True),
            sa.Column(
                "service_geom", Geometry("POINT", srid=4326), nullable=True
            ),
            sa.Column(
                "service_radius_km",
                sa.Integer(),
                nullable=False,
                server_default="15",
            ),
            sa.Column(
                "status",
                sa.String(16),
                nullable=False,
                server_default="active",
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )
        op.create_index(
            "ix_installer_profiles_sub", "installer_profiles", ["sub"], unique=True
        )
        op.create_index(
            "ix_installer_profiles_status", "installer_profiles", ["status"]
        )

    if "installer_sites" not in existing:
        op.create_table(
            "installer_sites",
            sa.Column("id", sa.BigInteger(), primary_key=True),
            sa.Column("installer_id", sa.BigInteger(), nullable=False),
            sa.Column("site_id", sa.BigInteger(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["installer_id"], ["installer_profiles.id"]
            ),
            sa.ForeignKeyConstraint(["site_id"], ["sites.id"]),
            sa.UniqueConstraint("site_id", name="uq_installer_sites_site"),
        )
        op.create_index(
            "ix_installer_sites_installer_id",
            "installer_sites",
            ["installer_id"],
        )
        op.create_index("ix_installer_sites_site_id", "installer_sites", ["site_id"])

    if "commission_entries" not in existing:
        op.create_table(
            "commission_entries",
            sa.Column("id", sa.BigInteger(), primary_key=True),
            sa.Column("installer_id", sa.BigInteger(), nullable=False),
            sa.Column("site_id", sa.BigInteger(), nullable=False),
            sa.Column("period", sa.String(7), nullable=False),
            sa.Column("amount_cents", sa.Integer(), nullable=False),
            sa.Column(
                "status",
                sa.String(16),
                nullable=False,
                server_default="accrued",
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["installer_id"], ["installer_profiles.id"]
            ),
            sa.ForeignKeyConstraint(["site_id"], ["sites.id"]),
            sa.UniqueConstraint(
                "installer_id", "site_id", "period", name="uq_commission_period"
            ),
        )
        op.create_index(
            "ix_commission_entries_installer_id",
            "commission_entries",
            ["installer_id"],
        )


def downgrade() -> None:
    op.drop_table("commission_entries")
    op.drop_table("installer_sites")
    op.drop_table("installer_profiles")
