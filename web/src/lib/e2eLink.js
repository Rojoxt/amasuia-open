const prefix = '#e2e-link='

export function encodeLink({ siteId, id, pubkey, expires }) {
  return `${prefix}${siteId}.${id}.${pubkey}.${expires}`
}

export function parseLink(hash, siteId, now = Date.now()) {
  if (!hash.startsWith(prefix) || hash.length > 160) return null
  const parts = hash.slice(prefix.length).split('.')
  if (parts.length !== 4) return null
  const [target, id, pubkey, expiry] = parts
  const expires = Number(expiry)
  const targetId = Number(target)
  if (
    !Number.isSafeInteger(targetId) || targetId <= 0 || target !== String(targetId) ||
    (siteId !== undefined && targetId !== siteId) ||
    !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(id) ||
    !/^[0-9a-f]{64}$/.test(pubkey) ||
    !Number.isSafeInteger(expires) || expires <= now || expires - now > 300000
  ) return null
  return { siteId: targetId, id, pubkey, expires }
}

export function evidenceLinkDestination(hash, now = Date.now()) {
  return parseLink(hash, undefined, now) ? `/configuracion${hash}` : null
}

export function readPastedEvidenceLink(value, origin, siteId, now = Date.now()) {
  let url
  try {
    url = new URL(value.trim())
  } catch {
    return null
  }
  if (url.origin !== origin || url.pathname !== '/configuracion' ||
      url.username || url.password || url.search) return null
  return parseLink(url.hash, siteId, now) ? url.hash : null
}

/** Punto de entrada del escáner de cámara: el QR codifica la URL completa
 * del portal, pero acepta también el fragmento desnudo (pegado de otra
 * fuente). Misma validación que el pegado manual — origen propio, ruta de
 * configuración, sitio correcto y ventana vigente. */
export function readScannedLink(value, origin, siteId, now = Date.now()) {
  const text = (value || '').trim()
  if (!text) return null
  if (text.startsWith(prefix)) return parseLink(text, siteId, now) ? text : null
  return readPastedEvidenceLink(text, origin, siteId, now)
}

/** Rol de ESTE navegador en la ceremonia de vinculación.
 * - 'anchor': tiene la llave original del sitio — es quien autoriza
 *   (escanea, confirma huella, firma el manifiesto, revoca).
 * - 'new-device': llave distinta o aún sin generar — es quien pide
 *   acceso mostrando su QR.
 * - 'none': el sitio no tiene E2E activo — no hay ceremonia que guiar.
 * La comprobación es una comparación de pubkeys — la autoridad real
 * sigue siendo criptográfica (la firma del manifiesto); esto solo guía
 * la interfaz para no ofrecer acciones imposibles en cada equipo. */
export function deviceRole(localPubkey, sitePubkey) {
  if (!sitePubkey) return 'none'
  return localPubkey === sitePubkey ? 'anchor' : 'new-device'
}
