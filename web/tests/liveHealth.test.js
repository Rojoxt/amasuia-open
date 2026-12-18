import assert from 'node:assert/strict'
import test from 'node:test'
import { indexLiveHealth, diagnosisMessage, LIVE_DIAGNOSES } from '../src/lib/liveHealth.js'

const payload = {
  agents: [{ id: 1, site_id: 10, online: true }],
  cameras: [
    { id: 100, host: '192.168.18.30', host_state: 'ok', diagnosis: 'ok', frame_age_s: 4 },
    { id: 101, host: '192.168.18.32', host_state: 'flapping', diagnosis: 'xvr_unstable', frame_age_s: null },
  ],
}

test('indexLiveHealth indexa cámaras por id', () => {
  const h = indexLiveHealth(payload)
  assert.equal(h.byCam.get(100).diagnosis, 'ok')
  assert.equal(h.byCam.get(101).host_state, 'flapping')
})

test('indexLiveHealth indexa estado de host para el grupo XVR', () => {
  const h = indexLiveHealth(payload)
  assert.equal(h.byHost.get('192.168.18.32'), 'flapping')
  assert.equal(h.byHost.get('192.168.18.30'), 'ok')
})

test('indexLiveHealth: el peor estado del host gana entre sus cámaras', () => {
  const h = indexLiveHealth({
    cameras: [
      { id: 1, host: '10.0.0.1', host_state: 'ok', diagnosis: 'ok' },
      { id: 2, host: '10.0.0.1', host_state: 'flapping', diagnosis: 'xvr_unstable' },
    ],
  })
  assert.equal(h.byHost.get('10.0.0.1'), 'flapping')
})

test('indexLiveHealth tolera payload nulo o vacío', () => {
  assert.equal(indexLiveHealth(null).byCam.size, 0)
  assert.equal(indexLiveHealth({}).byHost.size, 0)
})

test('cada diagnóstico conocido tiene mensaje en lenguaje llano', () => {
  for (const diag of LIVE_DIAGNOSES) {
    const msg = diagnosisMessage(diag)
    assert.equal(typeof msg, 'string')
    assert.ok(msg.length > 10, `${diag} sin mensaje`)
  }
})

test('distingue cámara caída de grabador inestable', () => {
  assert.notEqual(diagnosisMessage('camera_down'), diagnosisMessage('xvr_unstable'))
  assert.match(diagnosisMessage('camera_down'), /cámara/i)
  assert.match(diagnosisMessage('xvr_unstable'), /grabador/i)
})

test('diagnóstico desconocido cae al mensaje genérico anterior', () => {
  assert.equal(diagnosisMessage('wtf'), diagnosisMessage('no_frame'))
  assert.equal(diagnosisMessage(undefined), diagnosisMessage('no_frame'))
})

test('explica cuando la política E2E pausa la vista remota', () => {
  assert.match(diagnosisMessage('e2e_protected'), /cifrado/i)
  assert.notEqual(diagnosisMessage('e2e_protected'), diagnosisMessage('edge_offline'))
})
