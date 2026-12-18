const ready = { phase: 'ready' }

export function createSeal() {
  let started = null
  let origin = null
  let lastFrame = 0
  let cooldownUntil = 0

  return function update(hands, time, aspect) {
    const interrupted = time - lastFrame > 2400
    lastFrame = time
    if (interrupted || hands.length !== 2 || time < cooldownUntil) {
      started = origin = null
      if (hands.length !== 2 || time < cooldownUntil) return ready
    }

    const distance = (a, b) => Math.hypot((a.x - b.x) * aspect, a.y - b.y)
    const [a, b] = hands
    const scale = (distance(a[0], a[9]) + distance(b[0], b[9])) / 2
    const gap = distance(a[8], b[8]) / Math.max(0.001, scale)
    if (gap <= 0.85) {
      started ??= time
      const progress = Math.min(1, (time - started) / 550)
      if (progress === 1) {
        origin = { x: (a[8].x + b[8].x) / 2, y: (a[8].y + b[8].y) / 2 }
      }
      return { phase: origin ? 'armed' : 'charging', progress }
    }
    if (origin && gap < 1.9) return { phase: 'armed', progress: 1 }
    const shot = origin
    started = origin = null
    if (!shot) return ready
    cooldownUntil = time + 1700
    return { phase: 'fire', origin: shot }
  }
}
