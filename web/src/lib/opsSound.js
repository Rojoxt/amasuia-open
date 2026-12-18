// Alertas sonoras del centro de operaciones — WebAudio puro, sin assets.
// El AudioContext solo puede arrancar tras un gesto del usuario
// (autoplay policy): se crea lazy y se reanuda en el primer click.

let ctx = null

function getCtx() {
  if (!ctx) {
    const AC = window.AudioContext || window.webkitAudioContext
    if (!AC) return null
    ctx = new AC()
  }
  if (ctx.state === 'suspended') ctx.resume().catch(() => {})
  return ctx
}

function tone(ac, freq, start, dur, type = 'sine', gain = 0.12) {
  const osc = ac.createOscillator()
  const g = ac.createGain()
  osc.type = type
  osc.frequency.value = freq
  g.gain.setValueAtTime(0, ac.currentTime + start)
  g.gain.linearRampToValueAtTime(gain, ac.currentTime + start + 0.02)
  g.gain.exponentialRampToValueAtTime(0.001, ac.currentTime + start + dur)
  osc.connect(g).connect(ac.destination)
  osc.start(ac.currentTime + start)
  osc.stop(ac.currentTime + start + dur + 0.05)
}

// critical: dos tonos alternados urgentes (x2) — sirena de sala
// high: doble beep agudo · escalated: blip corto · low/med: nada
export function playIncidentAlert(severity, type) {
  const ac = getCtx()
  if (!ac) return
  try {
    if (type === 'incident.escalated') {
      tone(ac, 660, 0, 0.15, 'triangle')
      tone(ac, 880, 0.18, 0.2, 'triangle')
      return
    }
    if (severity === 'critical') {
      for (const off of [0, 0.55]) {
        tone(ac, 880, off, 0.22, 'square', 0.08)
        tone(ac, 620, off + 0.26, 0.22, 'square', 0.08)
      }
    } else if (severity === 'high') {
      tone(ac, 780, 0, 0.14)
      tone(ac, 780, 0.2, 0.14)
    }
    // low/med: silencio deliberado — la sala no debe volverse ruidosa
  } catch {
    // audio no disponible — la alerta visual ya se mostró
  }
}
