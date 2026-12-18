// Parseo del manifiesto firmado de política E2E (base64 JSON).
// El manifiesto es la lista autoritativa de equipos autorizados a
// leer la evidencia del sitio — el servidor solo lo transporta.
export function parsePolicyDevices(payload) {
  if (!payload) return []
  try {
    const { devices } = JSON.parse(atob(payload))
    return Array.isArray(devices) ? devices : []
  } catch {
    return []
  }
}
