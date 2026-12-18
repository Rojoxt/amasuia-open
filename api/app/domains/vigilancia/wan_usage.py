"""Procesamiento de la serie WAN atribuible al box (track 2).

`agent_net_samples` guarda contadores acumulados por operación desde el
arranque del edge (una fila por heartbeat, ~30 s). Este módulo convierte
contadores en deltas por ventana temporal: los bytes de una operación
entre dos muestras consecutivas se atribuyen al bucket de la muestra
posterior. Si el contador baja, el edge reinició el proceso — el delta
no puede ser negativo: se cuentan los bytes acumulados desde el reinicio
(cota inferior honesta, los bytes previos a la primera muestra tras el
reinicio son desconocidos) y se registra el reset.
"""

from datetime import UTC, datetime


def compute_wan_series(
    samples: list[tuple[datetime, dict]], bucket_seconds: int = 900
) -> dict:
    """Convierte muestras `(ts, counters)` ordenadas por ts en serie por buckets.

    Devuelve buckets con bytes por operación, totales por operación,
    número de resets detectados y de muestras consumidas.
    """
    if not samples:
        return {
            "buckets": [],
            "totals_per_op": {},
            "total_bytes": 0,
            "resets": 0,
            "samples": 0,
            "first_at": None,
            "last_at": None,
            "max_gap_seconds": None,
        }

    def bucket_start(ts: datetime) -> int:
        epoch = int(ts.timestamp())
        return epoch - (epoch % bucket_seconds)

    buckets: dict[int, dict[str, int]] = {}
    totals: dict[str, int] = {}
    resets = 0

    prev_counters = samples[0][1]
    for ts, counters in samples[1:]:
        start = bucket_start(ts)
        bucket = buckets.setdefault(start, {})
        ops = set(counters) | set(prev_counters)
        for op in ops:
            current = counters.get(op, 0)
            previous = prev_counters.get(op, 0)
            if current >= previous:
                delta = current - previous
            else:
                # Reset por reinicio del edge: los bytes acumulados
                # desde el arranque son la cota inferior del tramo.
                delta = current
                resets += 1
            if delta <= 0:
                continue
            bucket[op] = bucket.get(op, 0) + delta
            totals[op] = totals.get(op, 0) + delta
        prev_counters = counters

    out_buckets = [
        {
            "start": datetime.fromtimestamp(start, tz=UTC).isoformat(),
            "bytes_per_op": dict(sorted(ops.items())),
            "total_bytes": sum(ops.values()),
        }
        for start, ops in sorted(buckets.items())
    ]
    return {
        "buckets": out_buckets,
        "totals_per_op": dict(sorted(totals.items())),
        "total_bytes": sum(totals.values()),
        "resets": resets,
        "samples": len(samples),
        "first_at": samples[0][0].isoformat(),
        "last_at": samples[-1][0].isoformat(),
        "max_gap_seconds": max(
            (
                (b[0] - a[0]).total_seconds()
                for a, b in zip(samples, samples[1:], strict=False)
            ),
            default=None,
        ),
    }
