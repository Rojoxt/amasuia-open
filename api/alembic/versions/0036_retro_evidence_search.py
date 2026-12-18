"""0036: búsqueda histórica en red vecinal (R51/R52).

Extiende evidence_requests con ventana temporal retroactiva (ts_from,
ts_to, class_hint, search_mode) y evidence_request_targets con estado de
consentimiento por solicitud (awaiting_consent, consented, denied,
searching, no_match), consent_at y match_count.

Idempotente.

Revision ID: 0036_retro_evidence_search
Revises: 0035_agent_retired_key_detection
"""

import sqlalchemy as sa

from alembic import op

revision = "0036_retro_evidence_search"
down_revision = "0035_agent_retired_key_detection"
branch_labels = None
depends_on = None

_REQ_COLS = {
    "search_mode": sa.Column(
        "search_mode", sa.String(10), nullable=False, server_default="forward"
    ),
    "ts_from": sa.Column("ts_from", sa.DateTime(timezone=True), nullable=True),
    "ts_to": sa.Column("ts_to", sa.DateTime(timezone=True), nullable=True),
    "class_hint": sa.Column("class_hint", sa.String(20), nullable=True),
}

_TGT_COLS = {
    "consent_at": sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True),
    "match_count": sa.Column("match_count", sa.Integer(), nullable=True),
}


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    req_cols = {c["name"] for c in insp.get_columns("evidence_requests")}
    for name, col in _REQ_COLS.items():
        if name not in req_cols:
            op.add_column("evidence_requests", col)

    tgt_cols = {c["name"] for c in insp.get_columns("evidence_request_targets")}
    for name, col in _TGT_COLS.items():
        if name not in tgt_cols:
            op.add_column("evidence_request_targets", col)

    op.alter_column(
        "evidence_request_targets",
        "status",
        existing_type=sa.String(16),
        type_=sa.String(24),
        existing_nullable=False,
    )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tgt_cols = {c["name"] for c in insp.get_columns("evidence_request_targets")}
    for name in _TGT_COLS:
        if name in tgt_cols:
            op.drop_column("evidence_request_targets", name)
    req_cols = {c["name"] for c in insp.get_columns("evidence_requests")}
    for name in _REQ_COLS:
        if name in req_cols:
            op.drop_column("evidence_requests", name)
