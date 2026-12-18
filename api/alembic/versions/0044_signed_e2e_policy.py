"""0044: transporte de políticas E2E firmadas por sitio."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0044_signed_e2e_policy"
down_revision = "0043_agent_net_samples"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = sa.inspect(op.get_bind()).get_columns("sites")
    if not any(column["name"] == "signed_e2e_policy" for column in columns):
        op.add_column("sites", sa.Column("signed_e2e_policy", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("sites", "signed_e2e_policy")
