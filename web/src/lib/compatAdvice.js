// Tier de despliegue según el adaptador de la marca — escalera
// edge/zero-edge del spec: 'native' (eventos nativos o agente embebido
// en XVR/NVR) vs 'generic' (necesita un dispositivo siempre encendido).
export function tierFor(entry) {
  const adapter = (entry?.adapter || '').toLowerCase()
  return adapter === 'dahua' || adapter === 'hikvision' ? 'native' : 'generic'
}
