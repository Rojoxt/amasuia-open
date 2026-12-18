"""Documentos legales publicados (términos/privacidad) desde admin."""

import sqlalchemy as sa

from alembic import op

revision = "0046_legal_documents"
down_revision = "0045_public_registration"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("legal_documents"):
        return
    op.create_table(
        "legal_documents",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("filename", sa.String(300), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("storage_key", sa.String(300), nullable=False),
        sa.Column("content_text", sa.Text, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean,
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column("uploaded_by", sa.String(64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_legal_documents_kind", "legal_documents", ["kind"])
    op.create_index(
        "ix_legal_documents_is_active", "legal_documents", ["is_active"]
    )
    # Una sola versión publicada por kind — el update previo a inactiva
    # y el insert corren en la misma transacción.
    op.create_index(
        "uq_legal_documents_active_kind",
        "legal_documents",
        ["kind"],
        unique=True,
        postgresql_where=sa.text("is_active"),
    )


def downgrade() -> None:
    op.drop_table("legal_documents")
