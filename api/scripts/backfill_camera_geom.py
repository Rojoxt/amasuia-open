"""Backfill de geom en cámaras registradas por el edge (spec GEO-IA B).

Histórico: `edge_register_camera` nunca seteaba geom — las 131 cámaras
del piloto SJM quedaron con geom NULL y el matcher de tracking las
ignora por completo. El fix de código (PR #144) aplica solo a
registros nuevos; este script completa las existentes copiando el
geom del sitio — las cámaras de un XVR comparten la posición del
edificio, que es lo que el owner capturó al crear el sitio.

Idempotente: solo toca cámaras con geom NULL cuyo sitio tiene geom.
No inventa posiciones: una cámara cuyo sitio tampoco tiene geom
queda NULL y se reporta.

Uso (dentro del contenedor api):
    python -m scripts.backfill_camera_geom            # dry-run
    python -m scripts.backfill_camera_geom --apply    # aplica
"""

from __future__ import annotations

import argparse
import asyncio

from sqlalchemy import func, select, update

from app.database import SessionLocal as async_session
from app.domains.vigilancia.models import Camera, Site


async def backfill(apply: bool) -> None:
    async with async_session() as db:
        null_cams = (
            (
                await db.execute(
                    select(Camera.id, Camera.site_id).where(Camera.geom.is_(None))
                )
            )
            .all()
        )
        if not null_cams:
            print("sin cámaras con geom NULL — nada que hacer")
            return

        site_ids = {sid for _, sid in null_cams}
        sites = {
            row[0]: row[1]
            for row in (
                await db.execute(
                    select(Site.id, Site.geom).where(
                        Site.id.in_(site_ids), Site.geom.isnot(None)
                    )
                )
            ).all()
        }

        fixable = [cid for cid, sid in null_cams if sid in sites]
        orphan = [cid for cid, sid in null_cams if sid not in sites]
        print(
            f"cámaras con geom NULL: {len(null_cams)} — "
            f"backfill desde el sitio: {len(fixable)}, "
            f"sin geom ni en el sitio (quedan NULL): {len(orphan)}"
        )
        if orphan:
            print(f"  ids huérfanas: {orphan[:20]}{'…' if len(orphan) > 20 else ''}")

        if not apply:
            print("dry-run — sin cambios (repetir con --apply)")
            return

        # UPDATE correlacionado: copia el geom del sitio a cada cámara
        # NULL del mismo sitio, en una sola sentencia.
        res = await db.execute(
            update(Camera)
            .where(Camera.geom.is_(None))
            .where(Camera.site_id.in_(sites.keys()))
            .values(
                geom=select(Site.geom)
                .where(Site.id == Camera.site_id)
                .scalar_subquery()
            )
        )
        await db.commit()
        print(f"aplicado: {res.rowcount} cámaras actualizadas")

        remaining = (
            await db.execute(
                select(func.count(Camera.id)).where(Camera.geom.is_(None))
            )
        ).scalar_one()
        print(f"geom NULL restantes: {remaining}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--apply", action="store_true", help="aplica los cambios (default: dry-run)"
    )
    args = ap.parse_args()
    asyncio.run(backfill(args.apply))


if __name__ == "__main__":
    main()
