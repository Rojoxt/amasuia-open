"""0030: evidencia on-demand por reporte ciudadano (R41/T98).

- cameras.assist_reports: opt-in del dueño para responder solicitudes
  de evidencia de reportes vecinos cercanos.
- evidence_requests: solicitud de un reporter con ubicación.
- evidence_request_targets: cámaras invitadas a responder.

Idempotente.

Revision ID: 0030_evidence_requests
Revises: 0029_federated_group
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0030_evidence_requests"
down_revision = "0029_federated_group"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    cols = {c["name"] for c in sa.inspect(bind).get_columns("cameras")}
    if "assist_reports" not in cols:
        op.add_column(
            "cameras",
            sa.Column(
                "assist_reports",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
        )
    tables = set(sa.inspect(bind).get_table_names())
    if "evidence_requests" not in tables:
        op.create_table(
            "evidence_requests",
            sa.Column("id", sa.BigInteger(), primary_key=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column("reporter_sub", sa.String(128), nullable=False),
            sa.Column("reporter_phone", sa.String(30), nullable=True),
            sa.Column("lat", sa.Float(), nullable=False),
            sa.Column("lon", sa.Float(), nullable=False),
            sa.Column("radius_m", sa.Integer(), nullable=False, server_default="300"),
            sa.Column("note", sa.String(500), nullable=True),
            sa.Column("incident_id", sa.BigInteger(), nullable=True),
            sa.Column(
                "status",
                sa.String(16),
                nullable=False,
                server_default="pending",
            ),
            sa.Column(
                "fulfilled_count", sa.Integer(), nullable=False, server_default="0"
            ),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"]),
        )
        op.create_index(
            "ix_evidence_requests_created_at",
            "evidence_requests",
            ["created_at"],
        )
        op.create_index(
            "ix_evidence_requests_reporter_sub",
            "evidence_requests",
            ["reporter_sub"],
        )
        op.create_index(
            "ix_evidence_requests_incident_id",
            "evidence_requests",
            ["incident_id"],
        )
        op.create_index(
            "ix_evidence_requests_status", "evidence_requests", ["status"]
        )
        op.create_index(
            "ix_evidence_requests_expires_at",
            "evidence_requests",
            ["expires_at"],
        )
    if "evidence_request_targets" not in tables:
        op.create_table(
            "evidence_request_targets",
            sa.Column("id", sa.BigInteger(), primary_key=True),
            sa.Column("request_id", sa.BigInteger(), nullable=False),
            sa.Column("camera_id", sa.BigInteger(), nullable=False),
            sa.Column("agent_id", sa.BigInteger(), nullable=True),
            sa.Column(
                "status",
                sa.String(16),
                nullable=False,
                server_default="queued",
            ),
            sa.Column("evidence_event_id", sa.BigInteger(), nullable=True),
            sa.Column("detail", postgresql.JSONB(), nullable=True),
            sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["request_id"], ["evidence_requests.id"]
            ),
            sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"]),
            sa.ForeignKeyConstraint(["agent_id"], ["agents.id"]),
            sa.ForeignKeyConstraint(["evidence_event_id"], ["events.id"]),
        )
        op.create_index(
            "ix_evidence_request_targets_request_id",
            "evidence_request_targets",
            ["request_id"],
        )
        op.create_index(
            "ix_evidence_request_targets_camera_id",
            "evidence_request_targets",
            ["camera_id"],
        )
        op.create_index(
            "ix_evidence_request_targets_status",
            "evidence_request_targets",
            ["status"],
        )


def downgrade() -> None:
    op.drop_table("evidence_request_targets")
    op.drop_table("evidence_requests")
    op.drop_column("cameras", "assist_reports")
