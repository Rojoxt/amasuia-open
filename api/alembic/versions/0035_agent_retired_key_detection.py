"""0035: detección de 401-loop del edge (retired device key).

- agents.retired_device_key_hash: la key activa anterior se preserva
  aquí al completarse una rotación. Un edge con pairing obsoleto la
  sigue presentando — y como su hash ya no cambia, es la huella exacta
  del "desvinculado" que antes era invisible.
- agents.stale_key_seen_at: última vez que ese edge presentó la key
  retirada. El watchdog la cruza con last_seen_at: si los intentos con
  key muerta son posteriores al último contacto bueno, el agente no
  está "sin internet" — está desvinculado y necesita re-pareo.

Idempotente.

Revision ID: 0035_agent_retired_key_detection
Revises: 0034_agent_pending_device_key
"""

import sqlalchemy as sa

from alembic import op

revision = "0035_agent_retired_key_detection"
down_revision = "0034_agent_pending_device_key"
branch_labels = None
depends_on = None

_COLS = {
    "retired_device_key_hash": sa.Column(
        "retired_device_key_hash", sa.String(64), nullable=True
    ),
    "stale_key_seen_at": sa.Column(
        "stale_key_seen_at", sa.DateTime(timezone=True), nullable=True
    ),
}


def upgrade() -> None:
    bind = op.get_bind()
    cols = [c["name"] for c in sa.inspect(bind).get_columns("agents")]
    for name, col in _COLS.items():
        if name not in cols:
            op.add_column("agents", col)


def downgrade() -> None:
    bind = op.get_bind()
    cols = [c["name"] for c in sa.inspect(bind).get_columns("agents")]
    for name in _COLS:
        if name in cols:
            op.drop_column("agents", name)
