"""0017: incidents a escala municipal — prioridad, distrito
denormalizado, asignación, SLA, feedback FP y stats horarias.

- incidents.district_code: copia del site al abrirse — el panel
  agrupa/filtra sin join por fila y el distrito queda congelado
  aunque el sitio se mueva de zona.
- incidents.priority_score: severity × multiplicador de kind ×
  confianza — ordena "qué atender primero" en vez de timestamp.
- incidents.assigned_to/assigned_at + sla_due_at: operación con
  varios operadores y métrica de cumplimiento municipal.
- incident_events.is_fp: el operador marca falsos positivos →
  etiquetas gratis para el dataset de evaluación (T66).
- incident_stats_hourly: agregado (hora, distrito, kind) →
  materializado por el worker; heatmap y tendencias sin escanear
  la tabla viva.

Revision ID: 0017_incident_priority_stats
Revises: 0016_device_tokens
"""

import sqlalchemy as sa

from alembic import op

revision = "0017_incident_priority_stats"
down_revision = "0016_device_tokens"
branch_labels = None
depends_on = None


def _cols(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    inc_cols = _cols("incidents")
    if "district_code" not in inc_cols:
        op.add_column(
            "incidents",
            sa.Column("district_code", sa.String(6)),
        )
        op.create_index("ix_incidents_district_code", "incidents", ["district_code"])
        # Backfill desde sites — congela el distrito del momento del
        # incidente (si el sitio cambia de zona, el histórico no miente)
        op.execute(
            "UPDATE incidents SET district_code = s.district_code "
            "FROM sites s WHERE s.id = incidents.site_id"
        )
    if "priority_score" not in inc_cols:
        op.add_column("incidents", sa.Column("priority_score", sa.Float))
        op.create_index("ix_incidents_priority_score", "incidents", ["priority_score"])
        op.execute(
            "UPDATE incidents SET priority_score = CASE severity "
            "WHEN 'critical' THEN 1.0 WHEN 'high' THEN 0.75 "
            "WHEN 'med' THEN 0.5 WHEN 'low' THEN 0.25 ELSE 0.5 END"
        )
    if "assigned_to" not in inc_cols:
        op.add_column("incidents", sa.Column("assigned_to", sa.String(64)))
        op.create_index("ix_incidents_assigned_to", "incidents", ["assigned_to"])
        op.add_column(
            "incidents",
            sa.Column("assigned_at", sa.DateTime(timezone=True)),
        )
        op.add_column("incidents", sa.Column("sla_due_at", sa.DateTime(timezone=True)))
        op.execute(
            "UPDATE incidents SET sla_due_at = opened_at + "
            "(CASE severity WHEN 'critical' THEN interval '15 minutes' "
            "WHEN 'high' THEN interval '1 hour' "
            "WHEN 'med' THEN interval '4 hours' "
            "ELSE interval '24 hours' END) WHERE status IN ('open','tracking')"
        )
    ie_cols = _cols("incident_events")
    if "is_fp" not in ie_cols:
        op.add_column(
            "incident_events",
            sa.Column("is_fp", sa.Boolean, server_default=sa.false()),
        )
    tables = sa.inspect(op.get_bind()).get_table_names()
    if "incident_stats_hourly" not in tables:
        op.create_table(
            "incident_stats_hourly",
            sa.Column("id", sa.BigInteger, primary_key=True),
            sa.Column("bucket_hour", sa.DateTime(timezone=True), nullable=False),
            sa.Column("district_code", sa.String(6)),
            sa.Column("kind", sa.String(30), nullable=False),
            sa.Column("count", sa.Integer, nullable=False, server_default="0"),
            sa.UniqueConstraint(
                "bucket_hour",
                "district_code",
                "kind",
                name="uq_ish",
                postgresql_nulls_not_distinct=True,
            ),
        )
        op.create_index("ix_ish_bucket", "incident_stats_hourly", ["bucket_hour"])


def downgrade() -> None:
    op.drop_table("incident_stats_hourly")
    op.drop_column("incident_events", "is_fp")
    op.drop_column("incidents", "sla_due_at")
    op.drop_column("incidents", "assigned_at")
    op.drop_column("incidents", "assigned_to")
    op.drop_column("incidents", "priority_score")
    op.drop_column("incidents", "district_code")
