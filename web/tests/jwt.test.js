import assert from 'node:assert/strict'
import test from 'node:test'
import { decodeJwt, isRegistrationAdmin, isStaffToken } from '../src/lib/jwt.js'

const b64url = (obj) =>
  Buffer.from(JSON.stringify(obj)).toString('base64url')
const jwt = (payload) => `${b64url({ alg: 'none' })}.${b64url(payload)}.sig`

test('decodeJwt decodifica el payload base64url', () => {
  const claims = { sub: 'u1', roles: ['police'], exp: 1 }
  assert.deepEqual(decodeJwt(jwt(claims)), claims)
})

test('decodeJwt devuelve null ante tokens malformados', () => {
  assert.equal(decodeJwt('no-es-jwt'), null)
  assert.equal(decodeJwt('a.!!.c'), null)
  assert.equal(decodeJwt(''), null)
})

test('isStaffToken: claim products NO acredita staff (vecinos lo llevan)', () => {
  // Desde 2026-12-17 identity emite products como entitlement de
  // producto también a ciudadanos — un vecino con products:["amasuia"]
  // es vecino. Tratarlo como staff abriría la UI de operador a todos.
  assert.equal(isStaffToken(jwt({ products: ['amasuia'] })), false)
  assert.equal(isStaffToken(jwt({ products: ['AMASUIA'] })), false)
})

test('isStaffToken: roles RBAC del identity-service → staff', () => {
  for (const role of ['police', 'pnp', 'serenazgo', 'admin', 'operator']) {
    assert.ok(isStaffToken(jwt({ roles: [role] })), role)
  }
  assert.ok(isStaffToken(jwt({ role: 'superadmin' })))
})

test('isStaffToken: ciudadano sin roles staff → false', () => {
  assert.equal(isStaffToken(jwt({ roles: ['citizen'] })), false)
  assert.equal(isStaffToken(jwt({ products: ['otro-producto'] })), false)
  assert.equal(isStaffToken(jwt({})), false)
  assert.equal(isStaffToken('basura'), false)
})

test('solo administradores pueden cambiar el registro', () => {
  for (const role of ['ADMIN', 'platform_admin', 'superadmin', 'amasuia_superadmin']) {
    assert.ok(isRegistrationAdmin(jwt({ roles: [role] })))
  }
  for (const role of ['operator', 'staff', 'owner', 'police', 'citizen']) {
    assert.equal(isRegistrationAdmin(jwt({ roles: [role] })), false)
  }
  assert.equal(isRegistrationAdmin(null), false)
})
