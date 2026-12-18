import assert from 'node:assert/strict'
import test from 'node:test'

import { parsePolicyDevices } from '../src/lib/evidencePolicy.js'

const encode = (obj) => btoa(JSON.stringify(obj))

test('parsePolicyDevices extrae los equipos del manifiesto firmado', () => {
  const payload = encode({ devices: [{ pubkey: 'aa' }, { pubkey: 'bb' }] })
  assert.equal(parsePolicyDevices(payload).length, 2)
})

test('parsePolicyDevices — manifiesto sin equipos devuelve lista vacía', () => {
  assert.deepEqual(parsePolicyDevices(encode({})), [])
})

test('parsePolicyDevices — payload nulo o inválido nunca explota', () => {
  assert.deepEqual(parsePolicyDevices(null), [])
  assert.deepEqual(parsePolicyDevices(undefined), [])
  assert.deepEqual(parsePolicyDevices('!!no-base64!!'), [])
  assert.deepEqual(parsePolicyDevices(btoa('no-json')), [])
})
