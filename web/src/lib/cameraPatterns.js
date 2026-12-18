// Lógica pura de patrones de alerta y acciones masivas (issue #206).
//
// El edge soporta reglas zone|line_cross|dwell|schedule|audio|classes
// (agent/rules.py). De esas, las que un ciudadano entiende como
// PATRÓN delictivo sin dibujar geometría son:
//   - dwell  → merodeo: algo permanece quieto demasiado tiempo en el encuadre
// zone/line_cross exigen dibujar polígonos (herramienta futura) y audio
// aún no está empaquetado en el edge del piloto — no se exponen.
// El filtro por clase (persona/auto/…) es la materia prima del pipeline,
// no un patrón: queda como configuración avanzada.

export const DWELL_OPTIONS = [15, 30, 60]

export function dwellRule(rules) {
  return (rules || []).find((r) => r.kind === 'dwell')
}

export function dwellConfig(seconds) {
  return { dwell_s: seconds }
}

// Estado de la regla dwell para la UI: activa/inactiva + duración.
export function dwellState(rules) {
  const rule = dwellRule(rules)
  if (!rule) return { active: false, seconds: 30 }
  return { active: rule.enabled !== false, seconds: rule.config?.dwell_s ?? 30 }
}

// Runner secuencial de acciones masivas con progreso. Concurrencia 1
// a propósito: 131 PATCHes en paralelo tumbarían el edge de red del
// usuario y el API rate-limit; en serie tarda segundos y no falla.
// Devuelve {done, failed, errors} y reporta onProgress(done,total).
export async function runBulk(items, fn, onProgress) {
  let done = 0
  const errors = []
  for (const item of items) {
    try {
      await fn(item)
    } catch (e) {
      errors.push({ item, error: e })
    }
    done += 1
    onProgress?.(done, items.length)
  }
  return { done, failed: errors.length, errors }
}

// Copy en lenguaje llano para los toggles (issue #206.3) — una sola
// fuente para que tarjeta y configuración no diverjan.
export const COPY = {
  assist: {
    title: 'Ayudar a mis vecinos',
    on: 'Ayudando a la red vecinal',
    off: 'Sin ayuda vecinal',
    help: 'Si un vecino cercano reporta un incidente, esta cámara puede aportar una captura — tú autorizas cada solicitud.',
  },
  push: {
    title: 'Avisarme al instante',
    help: 'Genera la URL para que la cámara te notifique directamente al detectar un patrón.',
  },
  dwell: {
    title: 'Merodeo',
    help: 'Alerta solo cuando una persona o vehículo permanece quieto más tiempo del elegido frente a tu cámara.',
  },
}
