"""0043: agent_net_samples — contadores WAN por operación del edge.

Medición WAN atribuible (track 1): el edge acumula bytes por tipo de
operación en su uplink y los reporta en cada heartbeat — una fila por
muestra. Deltas y análisis por SQL, sin UI en v1. Reset de contador
(reinicio del edge) se detecta cuando el acumulado baja.

Idempotente.

Revision ID: 0043_agent_net_samples
Revises: 0042_e2e_devices
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0043_agent_net_samples"
down_revision = "0042_e2e_devices"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "agent_net_samples" in insp.get_table_names():
        return
    op.create_table(
        "agent_net_samples",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("agent_id", sa.BigInteger, sa.ForeignKey("agents.id"), nullable=False, index=True),
        sa.Column("counters", JSONB, nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), server_default=sa.func.now(), index=True),
    )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "agent_net_samples" in insp.get_table_names():
        op.drop_table("agent_net_samples")
