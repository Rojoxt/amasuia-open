import test from 'node:test'
import assert from 'node:assert/strict'
import {
  normalizeRuntimeTrace,
  describeToolCall,
  describeApproval,
  toolLabel,
} from '../src/lib/runtimeTrace.js'

test('sin meta.runtime no hay traza', () => {
  assert.equal(normalizeRuntimeTrace(null), null)
  assert.equal(normalizeRuntimeTrace({}), null)
  assert.equal(normalizeRuntimeTrace({ runtime: null }), null)
})

test('traza conserva run_id, estado y conteo verificados por backend', () => {
  const trace = normalizeRuntimeTrace({
    runtime: {
      run_id: 'run_' + 'a'.repeat(32),
      status: 'completed',
      tool_calls_count: 1,
      tool_calls: [
        {
          name: 'amasuia_create_evidence_request',
          status: 'completed',
          result: { request_id: 'req-99', created: true, camera_id: 'cam-1' },
        },
      ],
    },
  })
  assert.equal(trace.runId, 'run_' + 'a'.repeat(32))
  assert.equal(trace.status, 'completed')
  assert.equal(trace.toolCalls.length, 1)
})

test('tool confirmada expone folio e identificadores verificados', () => {
  const d = describeToolCall({
    name: 'amasuia_create_evidence_request',
    status: 'completed',
    result: { request_id: 'req-99', created: true },
  })
  assert.equal(d.verified, true)
  const folio = d.refs.find((r) => r.kind === 'request')
  assert.equal(folio.id, 'req-99')
  assert.equal(folio.verified, true)
  assert.match(d.label, /evidencia/i)
})

test('resultado sin confirmación del backend no se muestra como confirmado', () => {
  const d = describeToolCall({
    name: 'amasuia_create_evidence_request',
    status: 'completed',
    result: { status: 'error' },
  })
  assert.equal(d.verified, false)
  assert.equal(d.refs.length, 0)
})

test('incident_id se expone como referencia de incidencia', () => {
  const d = describeToolCall({
    name: 'amasuia_escalate_to_human',
    status: 'completed',
    result: { incident_id: 'inc-7', created: true },
  })
  const inc = d.refs.find((r) => r.kind === 'incident')
  assert.equal(inc.id, 'inc-7')
})

test('aprobación pendiente presenta acción concreta y motivo', () => {
  const d = describeApproval({
    approval_id: 'approval_' + 'b'.repeat(32),
    tool_name: 'amasuia_create_evidence_request',
    decision: 'pending',
    reason: 'La herramienta requiere confirmación humana',
  })
  assert.equal(d.pending, true)
  assert.match(d.action, /evidencia/i)
  assert.match(d.reason, /confirmación humana/)
  assert.equal(d.decisionLabel, 'Pendiente de aprobación')
})

test('aprobación resuelta traduce decisiones', () => {
  assert.equal(describeApproval({ decision: 'approved' }).decisionLabel, 'Aprobada')
  assert.equal(describeApproval({ decision: 'denied' }).decisionLabel, 'Rechazada')
  assert.equal(describeApproval({ decision: 'timeout' }).decisionLabel, 'Expirada')
})

test('toolLabel humaniza nombres desconocidos sin inventar', () => {
  assert.equal(toolLabel('amasuia_get_my_edges'), 'Diagnóstico de tus cámaras')
  assert.equal(toolLabel('otra_tool_rara'), 'otra tool rara')
  assert.equal(toolLabel(''), 'Acción')
})
