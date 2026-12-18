export const elements = {
  fire: { label: 'Fuego', cue: 'Junta los índices, espera el sello y separa las manos.', effect: 'Aliento de fuego', hands: 2 },
  water: { label: 'Agua', cue: 'Levanta una mano y gira la muñeca hacia un lado, como una ola.', effect: 'Ola de agua', hands: 1 },
  air: { label: 'Aire', cue: 'Muestra una mano y elévala de un impulso.', effect: 'Ráfaga de aire', hands: 1 },
  earth: { label: 'Tierra', cue: 'Muestra ambas manos y empújalas hacia abajo juntas.', effect: 'Muro de tierra', hands: 2 },
}

const wrist = hand => hand[0]

export function createMotionGesture(element) {
  const samples = []
  let cooldownUntil = 0
  let lastComplete = null
  return (hands, time, aspect) => {
    if (time < cooldownUntil) {
      samples.length = 0
      return { phase: 'ready' }
    }
    if (hands.length !== elements[element].hands) {
      if (element !== 'earth' || lastComplete === null || time - lastComplete > 500) {
        samples.length = 0
      }
      return { phase: 'ready' }
    }
    lastComplete = time
    const wrists = hands.map(wrist).sort((a, b) => a.x - b.x)
    const palmSizes = hands.map(hand => Math.hypot((hand[9].x - hand[0].x) * aspect, hand[9].y - hand[0].y))
    const palm = hands[0][9]
    const dx = (palm.x - wrists[0].x) * aspect
    const dy = palm.y - wrists[0].y
    const angle = Math.hypot(dx, dy) >= 0.035 ? Math.atan2(dy, dx) : null
    if (samples.length && time - samples.at(-1).time > 700) samples.length = 0
    while (samples.length && time - samples[0].time > 1200) samples.shift()
    const triggered = samples.some(sample => {
      if (time - sample.time < 150) return false
      if (element === 'water') {
        if (angle === null || sample.angle === null) return false
        const turn = Math.atan2(Math.sin(angle - sample.angle), Math.cos(angle - sample.angle))
        return Math.abs(turn) >= 0.9 && Math.abs(wrists[0].y - sample.wrists[0].y) < 0.22
      }
      if (element === 'air') return sample.wrists[0].y - wrists[0].y > 0.19
      const threshold = Math.max(0.045, Math.min(0.17, sample.handSize * 0.7))
      return wrists.every((point, i) => point.y - sample.wrists[i].y > threshold)
    })
    if (!triggered) {
      samples.push({ time, wrists, angle, handSize: Math.max(...palmSizes) })
      return { phase: 'ready' }
    }
    samples.length = 0
    cooldownUntil = time + 1700
    const origin = {
      x: wrists.reduce((sum, point) => sum + point.x, 0) / wrists.length,
      y: wrists.reduce((sum, point) => sum + point.y, 0) / wrists.length,
    }
    return { phase: 'fire', origin }
  }
}
