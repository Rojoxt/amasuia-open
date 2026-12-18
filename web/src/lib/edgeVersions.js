// Fuente de verdad manual de versiones del edge — actualizar en cada
// release (mismo criterio que las traducciones). Los SHA-256 se calculan
// sobre los binarios exactos publicados en /downloads/.
export const EDGE_PC_CURRENT = {
  version: '1.4.9',
  date: '2026-12-18',
  sha256: 'e999fcd115f28131b225447a15e65be4b4967b65e41142ce8dead490d9b7c992',
  sizeMB: 90,
}

export const APK_CURRENT = {
  version: '1.1.1',
  date: '2026-12-02',
  sha256: '2c721ece59f3f0d9e6e1a04fedafadb128dd6580595b2d519c1a294ce80850ae',
  sizeMB: 118,
}

// Historial del edge PC — más reciente primero.
// Una entrada por día de publicación: si un mismo día salieron varias
// versiones, se conserva la más alta del día y sus cambios concatenan
// los de las versiones intermedias de ese día.
export const EDGE_PC_HISTORY = [
  {
    version: '1.4.9',
    date: '2026-12-18',
    changes: [
      'Soporte para modelos de detección especializados en videovigilancia (CCTV nocturno) además del modelo genérico — activación por sitio sin reinstalar',
      'Corrige las detecciones en el borde del encuadre que podían romper las reglas de zona, línea y permanencia',
    ],
  },
  {
    version: '1.4.8',
    date: '2026-12-08',
    changes: [
      'Cifrado extremo a extremo multi-dispositivo: la evidencia se sella para cada dispositivo vinculado del ciudadano',
      'Medición del ancho de banda real por operación en el heartbeat — diagnóstico preciso del uplink',
    ],
  },
  {
    version: '1.4.7',
    date: '2026-12-04',
    changes: [
      'La protección E2E sigue activa si falla la descarga de configuración',
      'Corrige la fusión de audio y video para usar señales de la misma cámara',
      'Corrige el bloqueo al actualizar automáticamente y la carga del modelo de audio',
      'Muestra la versión del agente en el registro de arranque',
      'Cifrado obligatorio en capturas a pedido y búsqueda histórica por páginas',
      'Reporte de capturas inaccesibles, no clasificadas y del límite de resultados',
      'Desde la versión 1.4.4 o anterior, actualiza sobre la instalación existente',
    ],
  },
  {
    version: '1.4.2',
    date: '2026-12-03',
    changes: [
      'Diagnóstico de reconexiones por grabador y de fallos de captura por cámara',
      'Fix crítico de custodia: una caída de internet ya no destruye evidencia válida — reintenta hasta que el servidor confirme',
      'Auto-actualización OTA: el edge se actualiza solo con manifiesto firmado, sin visitas de campo',
      'Las clases del modelo de detección viajan firmadas en el manifiesto OTA',
    ],
  },
  {
    version: '1.4.0',
    date: '2026-12-02',
    changes: [
      'Estabilidad a escala multi-canal: debounce anti-flap de eventos, expiración del buffer a 72h',
      'Mejoras de resiliencia del uplink con muchas cámaras simultáneas',
      'Fix crítico: fuga de conexiones SQLite en el buffer local (el agente se degradaba tras días encendido)',
      'La evidencia nunca se descarta sin confirmación real del servidor (ack estricto)',
      'Hikvision: caché y semáforo de snapshots (mismo patrón que Dahua)',
    ],
  },
  {
    version: '1.3.0',
    date: '2026-12-01',
    changes: [
      'Búsqueda histórica vecinal sellada a la clave del ciudadano que reporta',
      'Fail-closed: sin clave del reportero la búsqueda se descarta sin subir un byte',
    ],
  },
  {
    version: '1.2.0',
    date: '2026-11-30',
    changes: [
      'Búsqueda histórica retro: escaneo del buffer local con filtro YOLO',
      'Respuesta a órdenes de evidencia con consentimiento del dueño',
    ],
  },
  {
    version: '1.1.0',
    date: '2026-11-29',
    changes: [
      'El instalador preserva cameras.yaml y pairing.json al actualizar',
      'Mejoras de estabilidad del uplink y reintentos',
    ],
  },
  {
    version: '1.0.0',
    date: '2026-11-17',
    changes: ['Primera versión del piloto: detección YOLO, cadena de custodia, cifrado E2E'],
  },
]
