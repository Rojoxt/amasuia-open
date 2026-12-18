import assert from 'node:assert/strict'
import test from 'node:test'
import { groupPendingConsent, selectedConsentTargets } from '../src/lib/consentTray.js'

test('agrupa por identificador de búsqueda aunque coincidan texto y franja', () => {
  const a = { request_id: 11, target_id: 81, note: 'Vehículo' }
  const b = { request_id: 12, target_id: 82, note: 'Vehículo' }
  const c = { request_id: 11, target_id: 83, note: 'Vehículo' }
  assert.deepEqual(groupPendingConsent([a, b, c]), [
    { key: 'request-11', targets: [a, c] },
    { key: 'request-12', targets: [b] },
  ])
})

test('órdenes sin identificador de búsqueda quedan en grupos individuales', () => {
  const a = { target_id: 81 }
  const b = { target_id: 82 }
  assert.deepEqual(groupPendingConsent([a, b]), [
    { key: 'target-81', targets: [a] },
    { key: 'target-82', targets: [b] },
  ])
})

test('la selección solo autoriza órdenes visibles de esa búsqueda', () => {
  const targets = [{ target_id: 81 }, { target_id: 83 }, { target_id: 84 }]
  assert.deepEqual(selectedConsentTargets(targets, new Set([81, 82, 83, 99])), [81, 83])
  assert.deepEqual(selectedConsentTargets(targets, new Set()), [])
})
