// Preferencia de modo de mapa por superficie — spec MAPA-ESTILO-GOOGLE.md.

export const MAP_STYLES = {
  dashboard: ['actual', 'google'],
  camaras: ['satelite', 'mapa'],
}

export const MAP_STYLE_DEFAULT = {
  dashboard: 'actual',
  camaras: 'satelite',
}

export const OSM_TILE_URL = 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png'
export const OSM_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
// Basemap del modo estilo Google: el mismo que usa dentario
// (patient-portal GoogleStyleMap) — OSM directo, sin API key.
export const GOOGLE_TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
export const GOOGLE_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
export const SATELLITE_TILE_URL =
  'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'
export const SATELLITE_ATTRIBUTION = 'Esri World Imagery'

export function mapStyleKey(surface) {
  return `amasuia-map-style:${surface}`
}

export function getMapStyle(surface) {
  const valid = MAP_STYLES[surface] || []
  const fallback = MAP_STYLE_DEFAULT[surface] || valid[0]
  try {
    const v = globalThis.localStorage?.getItem(mapStyleKey(surface))
    return valid.includes(v) ? v : fallback
  } catch {
    return fallback
  }
}

export function setMapStyle(surface, value) {
  if (!(MAP_STYLES[surface] || []).includes(value)) return false
  try {
    globalThis.localStorage?.setItem(mapStyleKey(surface), value)
  } catch {
    // storage bloqueado — la preferencia simplemente no persiste
  }
  return true
}
