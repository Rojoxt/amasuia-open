"""Flags de visibilidad de binarios en /descargar."""

import sqlalchemy as sa

from alembic import op

revision = "0047_download_flags"
down_revision = "0046_legal_documents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("download_flags"):
        return
    op.create_table(
        "download_flags",
        sa.Column("kind", sa.String(40), primary_key=True),
        sa.Column(
            "enabled", sa.Boolean, nullable=False, server_default=sa.true()
        ),
        sa.Column("updated_by", sa.String(64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("download_flags")
