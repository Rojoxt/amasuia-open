"""0034: rotación de device_key con gracia (M-fix UX).

- agents.pending_device_key_hash: al generar un código de vinculación,
  la nueva key se guarda aquí en vez de reemplazar la activa. La key
  vieja sigue autenticando hasta que la nueva se use por primera vez —
  generar el código y no completar el pareo ya no desconecta al edge
  (observado en prod: usuario rotó sin saberlo desde otra laptop y el
  box quedó botando 401 permanentemente).

Idempotente.

Revision ID: 0034_agent_pending_device_key
Revises: 0033_chat_sessions
"""

import sqlalchemy as sa

from alembic import op

revision = "0034_agent_pending_device_key"
down_revision = "0033_chat_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    cols = [c["name"] for c in sa.inspect(bind).get_columns("agents")]
    if "pending_device_key_hash" not in cols:
        op.add_column(
            "agents",
            sa.Column("pending_device_key_hash", sa.String(64), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    cols = [c["name"] for c in sa.inspect(bind).get_columns("agents")]
    if "pending_device_key_hash" in cols:
        op.drop_column("agents", "pending_device_key_hash")
