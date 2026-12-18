"""Initial: extensión PostGIS + esquema completo del dominio vigilancia.

Las tablas se crean desde los modelos (create_all) — greenfield, no hay
datos previos que migrar. Las migraciones siguientes serán diffs manuales
o autogenerate.

Revision ID: 0001_initial
Revises:
Create Date: 2026-10-14
"""

from alembic import op
from app.models import Base

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis_topology")
    Base.metadata.create_all(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    Base.metadata.drop_all(op.get_bind(), checkfirst=True)
