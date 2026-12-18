// Diagnóstico de frames en vivo (issue #207) — traduce la respuesta
// de GET /vigilancia/cameras/live-health/ a mensajes accionables.
//
// Antes todo fallo era el mismo «el edge no ha publicado» mudo; ahora
// la API combina frescura de frames, watchdog de señal y salud de los
// loops del edge (flapping por XVR, rachas capture/upload) y la UI
// distingue quién falla: la cámara, el grabador, la subida o el edge.

export const LIVE_DIAGNOSES = [
  'ok',
  'camera_down',
  'xvr_unstable',
  'capture_failing',
  'upload_failing',
  'edge_offline',
  'stale',
  'no_frame',
  'e2e_protected',
]

const MESSAGES = {
  ok: 'Capturando con normalidad',
  camera_down: 'La cámara no tiene señal — revisa su cableado o alimentación en el grabador',
  xvr_unstable: 'El grabador está inestable — el edge reintenta la conexión en bucle',
  capture_failing: 'El edge no logra leer video de esta cámara — revisa su canal en el grabador',
  upload_failing: 'El video se captura pero no llega a la nube — revisa la internet del equipo',
  edge_offline: 'Tu edge está desconectado — ninguna cámara puede mostrar video',
  stale: 'La captura de esta cámara se detuvo — el último frame es viejo',
  e2e_protected: 'Vista en vivo pausada para proteger el cifrado de esta instalación',
  no_frame: 'Sin frame — el edge no ha publicado',
}

export function diagnosisMessage(diag) {
  return MESSAGES[diag] || MESSAGES.no_frame
}

// Indexa el payload una sola vez — la grilla consulta por cámara y por
// host sin recorrer arrays en cada render.
export function indexLiveHealth(payload) {
  const byCam = new Map()
  const byHost = new Map()
  if (!payload || !Array.isArray(payload.cameras)) return { byCam, byHost }
  for (const c of payload.cameras) {
    byCam.set(c.id, c)
    // El peor estado gana si el host tiene varias cámaras — un XVR
    // flapping afecta a todo su grupo aunque una cámara capture bien.
    if (c.host) {
      const prev = byHost.get(c.host)
      if (!prev || prev === 'ok' || c.host_state === 'flapping') {
        byHost.set(c.host, c.host_state)
      }
    }
  }
  return { byCam, byHost }
}
