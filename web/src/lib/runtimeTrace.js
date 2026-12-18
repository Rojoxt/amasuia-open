// Traza de ejecución del runtime persistida por el API en
// `ChatMessage.meta.runtime` (amasuia-api #188). El portal muestra
// estados e identificadores de herramientas ÚNICAMENTE con lo que el
// backend verificó — el texto libre del asistente no acredita nada
// (hallazgo SEGUIMIENTO-PENDIENTES-2026-12-04). Los argumentos de las
// herramientas nunca se persisten, así que aquí no pueden aparecer.

const TOOL_LABELS = {
  amasuia_get_my_incidents: 'Consulta de tus incidencias',
  amasuia_get_report_status: 'Consulta de estado de reporte',
  amasuia_get_nearby_activity: 'Consulta de actividad cercana',
  amasuia_get_my_edges: 'Diagnóstico de tus cámaras',
  amasuia_escalate_to_human: 'Escalamiento a un operador humano',
  amasuia_create_evidence_request: 'Solicitud de evidencia en cámaras',
  amasuia_create_retro_evidence_request: 'Solicitud de búsqueda histórica',
  amasuia_draft_complaint: 'Borrador de denuncia formal',
}

export function toolLabel(name) {
  if (!name) return 'Acción'
  if (TOOL_LABELS[name]) return TOOL_LABELS[name]
  return String(name).replace(/_/g, ' ')
}

// Referencias verificables: solo las claves que el API sanitiza desde
// el resultado real de la herramienta. `verified` significa "el
// backend ejecutó la herramienta y devolvió este identificador" — no
// es una afirmación del modelo.
const REF_KEYS = [
  ['incident_id', 'incident', 'Incidencia'],
  ['request_id', 'request', 'Solicitud'],
  ['evidence_event_id', 'evidence', 'Evidencia'],
  ['camera_id', 'camera', 'Cámara'],
  ['agent_id', 'agent', 'Agente'],
]

export function describeToolCall(tc) {
  const result = tc?.result && typeof tc.result === 'object' ? tc.result : {}
  const refs = []
  for (const [key, kind, label] of REF_KEYS) {
    const value = result[key]
    if (value === null || value === undefined || value === '') continue
    if (!['string', 'number'].includes(typeof value)) continue
    refs.push({ kind, label, id: String(value), verified: true })
  }
  // Confirmado solo cuando el backend devolvió un identificador de la
  // acción o marcó `created` — una consulta de lectura no "confirma"
  // nada y un error jamás se presenta como éxito.
  const created = result.created === true
  const hasActionRef = refs.some((r) => ['incident', 'request', 'evidence'].includes(r.kind))
  const errored = result.status === 'error' || tc?.status === 'error'
  return {
    name: tc?.name || '',
    label: toolLabel(tc?.name),
    status: tc?.status || null,
    verified: !errored && (created || hasActionRef),
    refs,
  }
}

const DECISION_LABELS = {
  pending: 'Pendiente de aprobación',
  approved: 'Aprobada',
  denied: 'Rechazada',
  timeout: 'Expirada',
}

export function describeApproval(ap) {
  const decision = ap?.decision || 'pending'
  return {
    approvalId: ap?.approval_id || null,
    action: toolLabel(ap?.tool_name),
    toolName: ap?.tool_name || null,
    decision,
    decisionLabel: DECISION_LABELS[decision] || decision,
    reason: typeof ap?.reason === 'string' ? ap.reason : null,
    pending: decision === 'pending',
  }
}

export function normalizeRuntimeTrace(meta) {
  const rt = meta?.runtime
  if (!rt || typeof rt !== 'object') return null
  const toolCalls = Array.isArray(rt.tool_calls) ? rt.tool_calls.map(describeToolCall) : []
  const approvals = Array.isArray(rt.approvals) ? rt.approvals.map(describeApproval) : []
  if (!rt.run_id && !toolCalls.length && !approvals.length) return null
  return {
    runId: rt.run_id || null,
    status: rt.status || null,
    toolCallsCount: typeof rt.tool_calls_count === 'number' ? rt.tool_calls_count : toolCalls.length,
    toolCalls,
    approvals,
  }
}
