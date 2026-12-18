"""0002: sites.contact_phone + tabla device_tokens.

Revision ID: 0002_contact_phone_device_tokens
Revises: 0001_initial
"""

import sqlalchemy as sa

from alembic import op

revision = "0002_contact_phone_device_tokens"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def _inspector():
    return sa.inspect(op.get_bind())


def upgrade() -> None:
    # 0001 crea el esquema desde los modelos actuales (create_all) —
    # en DB fresca estos objetos ya existen: ser idempotente.
    insp = _inspector()
    if "contact_phone" not in {c["name"] for c in insp.get_columns("sites")}:
        op.add_column("sites", sa.Column("contact_phone", sa.String(20), nullable=True))
    if "device_tokens" not in insp.get_table_names():
        op.create_table(
            "device_tokens",
            sa.Column("id", sa.BigInteger(), primary_key=True),
            sa.Column("user_id", sa.String(64), index=True),
            sa.Column("token", sa.String(300), unique=True),
            sa.Column("platform", sa.String(15), server_default="android"),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
            ),
        )


def downgrade() -> None:
    insp = _inspector()
    if "device_tokens" in insp.get_table_names():
        op.drop_table("device_tokens")
    if "contact_phone" in {c["name"] for c in insp.get_columns("sites")}:
        op.drop_column("sites", "contact_phone")
