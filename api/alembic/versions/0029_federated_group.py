"""0029: grupo federado cross-sitio en incidents.

federated_group: agrupa incidentes de sitios opted-in vecinos que
probablemente son el mismo hecho físico (piloto urbanización).
No fusiona custodia — cada incidente sigue siendo de su sitio.

Idempotente.

Revision ID: 0029_federated_group
Revises: 0028_pending_clips
"""

import sqlalchemy as sa

from alembic import op

revision = "0029_federated_group"
down_revision = "0028_pending_clips"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("incidents")}
    if "federated_group" in cols:
        return
    op.add_column(
        "incidents",
        sa.Column("federated_group", sa.String(40), nullable=True),
    )
    op.create_index(
        "ix_incidents_federated_group", "incidents", ["federated_group"]
    )


def downgrade() -> None:
    op.drop_index("ix_incidents_federated_group", "incidents")
    op.drop_column("incidents", "federated_group")
