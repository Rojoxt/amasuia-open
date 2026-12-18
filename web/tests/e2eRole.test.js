import assert from 'node:assert/strict'
import test from 'node:test'

const { deviceRole } = await import('../src/lib/e2eLink.js')

const SITE_KEY = 'ab'.repeat(32)
const OTHER_KEY = 'cd'.repeat(32)

test('deviceRole: misma pubkey del sitio es el ancla que autoriza', () => {
  assert.equal(deviceRole(SITE_KEY, SITE_KEY), 'anchor')
})

test('deviceRole: llave distinta es equipo nuevo que pide vinculación', () => {
  assert.equal(deviceRole(OTHER_KEY, SITE_KEY), 'new-device')
})

test('deviceRole: sin llave local es equipo nuevo (aún no generada)', () => {
  assert.equal(deviceRole(null, SITE_KEY), 'new-device')
})

test('deviceRole: sitio sin E2E no tiene rol que mostrar', () => {
  assert.equal(deviceRole(SITE_KEY, null), 'none')
  assert.equal(deviceRole(null, null), 'none')
})
