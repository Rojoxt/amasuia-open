"""Escalamiento retroactivo de incidentes por detecciones cloud (spec GEO-IA C2).

El feedback loop del worker (PR spec-c) solo aplica a jobs `detect`
nuevos. Las 4.229 detections ya archivadas en prod nunca realimentaron:
al momento del despliegue había 46 incidentes abiertos low/med con
`person` confirmada en la segunda pasada y 3 con contenedor — señal
de intrusión real archivada sin efecto.

Este script re-corre la misma lógica (`_feedback_incident`) sobre cada
evento con detections cuyo incidente sigue open/tracking. Idempotente:
el feedback no degrada ni re-escala lo ya escalado (la segunda corrida
es no-op). Dry-run por defecto.

Uso (dentro del contenedor api):
    python -m scripts.retro_escalate_incidents            # dry-run
    python -m scripts.retro_escalate_incidents --apply    # aplica
"""

from __future__ import annotations

import argparse
import asyncio
from collections import defaultdict

from sqlalchemy import select

from app.database import SessionLocal
from app.domains.vigilancia.models import (
    Detection,
    Event,
    Incident,
    IncidentEvent,
)
from app.worker import _feedback_incident


async def retro(apply: bool) -> None:
    async with SessionLocal() as db:
        # incidentes open/tracking con al menos una detection en sus eventos
        rows = (
            await db.execute(
                select(IncidentEvent.event_id, Incident.id)
                .join(Incident, Incident.id == IncidentEvent.incident_id)
                .join(Detection, Detection.event_id == IncidentEvent.event_id)
                .where(Incident.status.in_(["open", "tracking"]))
            )
        ).all()
        if not rows:
            print("sin candidatos — nada que hacer")
            return

        # clases detectadas por evento (una pasada)
        ev_ids = {ev for ev, _ in rows}
        det_rows = (
            await db.execute(
                select(Detection.event_id, Detection.cls).where(
                    Detection.event_id.in_(ev_ids)
                )
            )
        ).all()
        classes_by_ev: dict[int, set] = defaultdict(set)
        for ev_id, cls in det_rows:
            classes_by_ev[ev_id].add(cls)

        inc_ids = {inc for _, inc in rows}
        print(
            f"candidatos: {len(ev_ids)} eventos con detections en "
            f"{len(inc_ids)} incidentes open/tracking"
        )
        if not apply:
            print("dry-run — sin cambios (repetir con --apply)")
            return

        escalated = 0
        seen_inc: set[int] = set()
        for ev_id, inc_id in rows:
            if inc_id in seen_inc:
                continue  # una escalada por incidente basta
            ev = await db.get(Event, ev_id)
            if ev is None:
                continue
            if await _feedback_incident(db, ev, classes_by_ev[ev_id]):
                escalated += 1
                seen_inc.add(inc_id)
        await db.commit()
        print(f"aplicado: {escalated} incidentes escalados")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--apply", action="store_true", help="aplica los cambios (default: dry-run)"
    )
    args = ap.parse_args()
    asyncio.run(retro(args.apply))


if __name__ == "__main__":
    main()
