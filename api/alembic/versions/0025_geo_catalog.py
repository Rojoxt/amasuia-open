"""0025: geo_units + geo_districts — catálogo UBIGEO (dominio geo).

geo_units: jerarquía dep/prov/dist con nombres INEI ("Miraflores,
Lima, Lima" en vez de "150137"). geo_districts: polígonos oficiales
para reverse-geocode lat/lon → ubigeo — los sitios ciudadanos quedan
jurisdiccionados automáticamente sin pedir el código al usuario.

Datos vía scripts/seed_geo.py (scripts/data/peru_distrital_simple.geojson).
Idempotente.

Revision ID: 0025_geo_catalog
Revises: 0024_staff_districts
"""

import geoalchemy2
import sqlalchemy as sa

from alembic import op

revision = "0025_geo_catalog"
down_revision = "0024_staff_districts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = sa.inspect(op.get_bind()).get_table_names()
    if "geo_units" not in tables:
        op.create_table(
            "geo_units",
            sa.Column("code", sa.String(6), primary_key=True),
            sa.Column("name", sa.String(120), nullable=False),
            sa.Column("level", sa.Integer(), nullable=False),
            sa.Column("parent_code", sa.String(4), nullable=True),
        )
        op.create_index("ix_geo_units_parent_code", "geo_units", ["parent_code"])
        op.create_index("ix_geo_units_level", "geo_units", ["level"])
        op.create_index("ix_geo_units_name", "geo_units", ["name"])
    if "geo_districts" not in tables:
        op.create_table(
            "geo_districts",
            sa.Column(
                "code",
                sa.String(6),
                sa.ForeignKey("geo_units.code"),
                primary_key=True,
            ),
            sa.Column(
                "geom",
                geoalchemy2.Geometry("MULTIPOLYGON", srid=4326),
                nullable=False,
            ),
        )


def downgrade() -> None:
    op.drop_table("geo_districts")
    op.drop_table("geo_units")
