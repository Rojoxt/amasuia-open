"""0004: sites.municipal_opt_in_at — doble opt-in N6.

Revision ID: 0004_site_municipal_opt_in_at
Revises: 0003_incident_resolution
"""

import sqlalchemy as sa

from alembic import op

revision = "0004_site_municipal_opt_in_at"
down_revision = "0003_incident_resolution"
branch_labels = None
depends_on = None


def _cols() -> set:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns("sites")}


def upgrade() -> None:
    if "municipal_opt_in_at" not in _cols():
        op.add_column(
            "sites",
            sa.Column("municipal_opt_in_at", sa.DateTime(timezone=True), nullable=True),
        )
    # Backfill: los sitios con opt_in previo conservan el flag pero sin
    # timestamp — el feed municipal los excluye hasta re-confirmar (N6).
    # Para no bloquear el piloto, los sembramos con el created_at como
    # fecha de consentimiento.
    op.execute(
        "UPDATE sites SET municipal_opt_in_at = created_at "
        "WHERE municipal_opt_in = true"
    )


def downgrade() -> None:
    if "municipal_opt_in_at" in _cols():
        op.drop_column("sites", "municipal_opt_in_at")
