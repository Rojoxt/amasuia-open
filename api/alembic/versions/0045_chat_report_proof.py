"""Vínculo privado entre un folio de chat y la prueba de teléfono del perfil."""

import sqlalchemy as sa

from alembic import op

revision = "0045_chat_report_proof"
down_revision = "0044_signed_e2e_policy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = sa.inspect(op.get_bind()).get_columns("chat_messages")
    if any(column["name"] == "report_verification_id" for column in columns):
        return
    op.add_column(
        "chat_messages",
        sa.Column(
            "report_verification_id",
            sa.BigInteger(),
            sa.ForeignKey("user_verifications.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("chat_messages", "report_verification_id")
