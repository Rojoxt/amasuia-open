"""Registro público por correo, cerrado si no hay configuración."""

import sqlalchemy as sa

from alembic import op

revision = "0045_public_registration"
down_revision = "0044_signed_e2e_policy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table('public_registration'):
        return
    op.create_table(
        "public_registration",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("enabled", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.CheckConstraint("id = 1", name="single_registration_policy"),
    )


def downgrade() -> None:
    op.drop_table("public_registration")
