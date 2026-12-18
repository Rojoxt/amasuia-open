import assert from 'node:assert/strict'
import test from 'node:test'
import { isPlatformToken } from '../src/lib/jwt.js'
import { matchingContacts, contactPreview } from '../src/lib/contactInbox.js'
import {
  districtLabel,
  refreshCountdownSeconds,
  roleRedirect,
  scopeZeroCause,
} from '../src/lib/dashboard.js'

const b64url = (obj) => Buffer.from(JSON.stringify(obj)).toString('base64url')
const jwt = (payload) => `${b64url({ alg: 'none' })}.${b64url(payload)}.sig`
const police = jwt({ roles: ['police'] })
const citizen = jwt({ roles: ['citizen'] })

test('superadmin mantiene el portal personal y la consola sin ampliar otros roles', () => {
  for (const claims of [{ roles: ['citizen', 'AMASUIA_SUPERADMIN'] }, { role: 'superadmin' }]) {
    assert.equal(roleRedirect(jwt(claims), 'citizen'), null)
    assert.equal(roleRedirect(jwt(claims), 'staff'), null)
    assert.equal(isPlatformToken(jwt(claims)), true)
  }
  for (const role of ['owner', 'staff', 'police', 'citizen', 'other_superadmin']) {
    assert.equal(isPlatformToken(jwt({ roles: [role] })), false)
  }
  assert.equal(roleRedirect(jwt({ roles: ['operator'] }), 'citizen'), '/dashboard')
})

test('bandeja busca por folio exacto y omite el identificador interno del actor', () => {
  const ticket = { id: 23, mensaje: 'Consulta del vecino\n\nactor: dev:interno' }
  const rows = [ticket, { id: 123 }]
  assert.equal(contactPreview(ticket), 'Consulta del vecino')
  assert.deepEqual(matchingContacts(rows, '#23'), [ticket])
  assert.deepEqual(matchingContacts(rows, 'VECINO'), [ticket])
  assert.deepEqual(matchingContacts(rows, 'interno'), [])
})

test('roleRedirect no intercepta la ausencia de token', () => {
  assert.equal(roleRedirect(null, 'staff'), null)
  assert.equal(roleRedirect(null, 'citizen'), null)
})

test('roleRedirect separa rutas policiales y ciudadanas', () => {
  assert.equal(roleRedirect(citizen, 'staff'), '/mi-cuenta')
  assert.equal(roleRedirect(police, 'citizen'), '/dashboard')
  assert.equal(roleRedirect(police, 'staff'), null)
  assert.equal(roleRedirect(citizen, 'citizen'), null)
})

test('scopeZeroCause prioriza jurisdicción, federación, inventario y offline', () => {
  const base = { active_cameras: 0 }
  assert.equal(scopeZeroCause(null), null)
  assert.equal(scopeZeroCause(base), null)
  assert.equal(scopeZeroCause({
    ...base,
    scope: { restricted: true, districts: [], visible_sites: 0, visible_cameras: 0 },
  }), 'no-jurisdiction')
  assert.equal(scopeZeroCause({
    ...base,
    scope: { restricted: true, districts: ['150133'], visible_sites: 0, visible_cameras: 0 },
  }), 'no-federated-sites')
  assert.equal(scopeZeroCause({
    ...base,
    scope: { restricted: true, districts: ['150133'], visible_sites: 1, visible_cameras: 0 },
  }), 'no-cameras')
  assert.equal(scopeZeroCause({
    ...base,
    scope: { restricted: true, districts: ['150133'], visible_sites: 1, visible_cameras: 2 },
  }), 'cameras-offline')
  assert.equal(scopeZeroCause({
    active_cameras: 1,
    scope: { restricted: true, districts: ['150133'], visible_sites: 1, visible_cameras: 2 },
  }), null)
  assert.equal(scopeZeroCause({
    ...base,
    scope: { restricted: false, districts: [], visible_sites: 0, visible_cameras: 0 },
  }), null)
})

test('refreshCountdownSeconds calcula el próximo refresh sin valores negativos', () => {
  assert.equal(refreshCountdownSeconds(10_000, 11_000, 5_000), 4)
  assert.equal(refreshCountdownSeconds(10_000, 14_999, 5_000), 1)
  assert.equal(refreshCountdownSeconds(10_000, 15_000, 5_000), 0)
  assert.equal(refreshCountdownSeconds(null, 15_000, 5_000), 0)
})

test('districtLabel prefiere nombre geo y cae al ubigeo', () => {
  assert.equal(districtLabel([{ code: '150137', name: 'Santa Anita, Lima, Lima' }]), 'Santa Anita, Lima, Lima')
  assert.equal(districtLabel([{ code: '150133' }, { code: '150101', name: null }]), '150133 · 150101')
  assert.equal(districtLabel([]), '')
  assert.equal(districtLabel(null), '')
})
