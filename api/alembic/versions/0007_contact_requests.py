"""0007: contact_requests — leads del formulario de la landing.

La tabla guarda cada envío de POST /vigilancia/contact/ para que el
equipo comercial los gestione (status new→contacted).

Revision ID: 0007_contact_requests
Revises: 0006_evidence_ledger
"""

import sqlalchemy as sa

from alembic import op

revision = "0007_contact_requests"
down_revision = "0006_evidence_ledger"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = sa.inspect(op.get_bind()).get_table_names()
    if "contact_requests" in tables:
        return
    op.create_table(
        "contact_requests",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("nombre", sa.String(120), nullable=False),
        sa.Column("email", sa.String(200), nullable=False),
        sa.Column("telefono", sa.String(30), nullable=True),
        sa.Column("organizacion", sa.String(200), nullable=True),
        sa.Column("mensaje", sa.Text, nullable=True),
        sa.Column("status", sa.String(15), nullable=False, server_default="new"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
    )


def downgrade() -> None:
    tables = sa.inspect(op.get_bind()).get_table_names()
    if "contact_requests" in tables:
        op.drop_table("contact_requests")
