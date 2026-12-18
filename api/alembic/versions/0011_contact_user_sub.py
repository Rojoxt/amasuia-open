"""0011: contact_requests.user_sub — vincula tickets al ciudadano autenticado.

Revision ID: 0011_contact_user_sub
Revises: 0010_delivery_live_nullable
"""

import sqlalchemy as sa

from alembic import op

revision = "0011_contact_user_sub"
down_revision = "0010_delivery_live_nullable"
branch_labels = None
depends_on = None


def _has_column(name: str) -> bool:
    # 0001 crea el esquema con create_all(modelos actuales) — en una
    # DB fresca la columna puede existir ya. Idempotente por diseño.
    cols = [
        c["name"] for c in sa.inspect(op.get_bind()).get_columns("contact_requests")
    ]
    return name in cols


def _has_index(name: str) -> bool:
    idx = [i["name"] for i in sa.inspect(op.get_bind()).get_indexes("contact_requests")]
    return name in idx


def upgrade() -> None:
    if not _has_column("user_sub"):
        op.add_column(
            "contact_requests",
            sa.Column("user_sub", sa.String(64), nullable=True),
        )
    if not _has_index("ix_contact_requests_user_sub"):
        op.create_index(
            "ix_contact_requests_user_sub", "contact_requests", ["user_sub"]
        )


def downgrade() -> None:
    if _has_index("ix_contact_requests_user_sub"):
        op.drop_index("ix_contact_requests_user_sub", table_name="contact_requests")
    if _has_column("user_sub"):
        op.drop_column("contact_requests", "user_sub")
