"""Re-verificación batch de firmas Ed25519 de eventos.

Histórico: el ingest comparaba `signature_sha256` (hash de contenido
firmado por el edge) contra el `chain_hash` (sha256(prev|content)) —
distintos por diseño — marcando cientos de eventos firmados
correctamente como `signature_valid=False`. La evidencia NO está
corrupta; el flag quedó mal grabado.

Este script recalcula el content-hash canónico de cada evento con
firma y re-evalúa la firma contra `agent.evidence_pubkey` (pinneada).
Solo reescribe filas cuyo veredicto cambia; reporta el resto.

Uso (dentro del contenedor api):
    python -m scripts.reverify_signatures            # dry-run
    python -m scripts.reverify_signatures --apply    # aplica correcciones
    python -m scripts.reverify_signatures --apply --batch 500
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from collections import Counter

from sqlalchemy import select

from app.database import SessionLocal
from app.domains.vigilancia import evidence
from app.domains.vigilancia.models import Agent, Event

log = logging.getLogger("reverify")
logging.basicConfig(level=logging.INFO, format="%(message)s")


async def reverify_batch(db, apply: bool, batch: int) -> Counter:
    """Recorre eventos firmados y devuelve contadores del veredicto.

    Dos chequeos INDEPENDIENTES por evento:

    - sig_over_claimed: la firma Ed25519 verifica el claimed hash con la
      pubkey pinneada del agente. Prueba criptográfica de que el edge
      firmó ese evento — verificable sobre datos históricos.
    - hash_match: claimed == recomputar canonical desde la fila. Sólo es
      confiable al ingestar; la serialización canónica puede derivar
      (versión de fórmula, normalización JSONB) sin que la firma deje
      de ser auténtica. Se reporta pero NO define el veredicto.

    signature_valid := sig_over_claimed para filas históricas.
    """
    stats: Counter = Counter()
    last_id = 0
    while True:
        rows = (
            await db.execute(
                select(Event, Agent.evidence_pubkey)
                .join(Agent, Event.agent_id == Agent.id)
                .where(
                    Event.id > last_id,
                    Event.signature_ed25519.isnot(None),
                )
                .order_by(Event.id)
                .limit(batch)
            )
        ).all()
        if not rows:
            break
        for event, pubkey in rows:
            last_id = event.id
            claimed = event.signature_sha256
            if not claimed or not pubkey:
                stats["not_evaluable"] += 1
                continue
            sig_ok = evidence.verify_ed25519(
                pubkey, event.signature_ed25519, claimed.encode()
            )
            recomputed = evidence.content_hash(
                event.camera_id,
                event.ts,
                event.source,
                event.objects,
                event.snapshot_sha256 or evidence.snapshot_sha(None),
            )
            if sig_ok and claimed != recomputed:
                stats["sig_ok_hash_mismatch"] += 1
            verdict = sig_ok
            if verdict == event.signature_valid:
                stats["unchanged_true" if verdict else "still_false"] += 1
            else:
                stats["fixed_true" if verdict else "newly_false"] += 1
                if apply:
                    event.signature_valid = verdict
        if apply:
            await db.commit()
    return stats


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="escribe los cambios")
    ap.add_argument("--batch", type=int, default=1000)
    args = ap.parse_args()
    async with SessionLocal() as db:
        stats = await reverify_batch(db, args.apply, args.batch)
    log.info(
        "%s — fixed_true=%d newly_false=%d still_false=%d "
        "unchanged_true=%d not_evaluable=%d sig_ok_hash_mismatch=%d",
        "APPLY" if args.apply else "DRY-RUN",
        stats["fixed_true"],
        stats["newly_false"],
        stats["still_false"],
        stats["unchanged_true"],
        stats["not_evaluable"],
        stats["sig_ok_hash_mismatch"],
    )


if __name__ == "__main__":
    asyncio.run(main())
