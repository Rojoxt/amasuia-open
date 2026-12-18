"""0033: asistente unificado web — chat_sessions + chat_messages.

Spec: apps/amasuia-web/specs/amasuia-platform/ASISTENTE-UNIFICADO.md

- chat_sessions: sesión por owner_key (user:<sub> | dev:<device_id>).
- chat_messages: turnos con role/agent_id/reply_to/attachments.

Idempotente.

Revision ID: 0033_chat_sessions
Revises: 0032_installers
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0033_chat_sessions"
down_revision = "0032_installers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    existing = sa.inspect(bind).get_table_names()

    if "chat_sessions" not in existing:
        op.create_table(
            "chat_sessions",
            sa.Column("id", sa.String(64), primary_key=True),
            sa.Column("owner_key", sa.String(160), nullable=False),
            sa.Column("title", sa.String(200), nullable=True),
            sa.Column("agent_target", sa.String(64), nullable=True),
            sa.Column("runtime_session_id", sa.String(128), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )
        op.create_index("ix_chat_sessions_owner_key", "chat_sessions", ["owner_key"])
        op.create_index("ix_chat_sessions_created_at", "chat_sessions", ["created_at"])

    if "chat_messages" not in existing:
        op.create_table(
            "chat_messages",
            sa.Column("id", sa.BigInteger(), primary_key=True),
            sa.Column("session_id", sa.String(64), nullable=False),
            sa.Column("role", sa.String(16), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("agent_id", sa.String(64), nullable=True),
            sa.Column("reply_to_id", sa.BigInteger(), nullable=True),
            sa.Column("attachments", postgresql.JSONB(), nullable=True),
            sa.Column("meta", postgresql.JSONB(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["session_id"], ["chat_sessions.id"], ondelete="CASCADE"
            ),
        )
        op.create_index("ix_chat_messages_session_id", "chat_messages", ["session_id"])
        op.create_index("ix_chat_messages_created_at", "chat_messages", ["created_at"])


def downgrade() -> None:
    op.drop_table("chat_messages")
    op.drop_table("chat_sessions")
