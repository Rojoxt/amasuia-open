import assert from 'node:assert/strict'
import test from 'node:test'
import { authErrorMessage } from '../src/lib/authErrors.js'
import { tierFor } from '../src/lib/compatAdvice.js'

const err = (detail, status = 400) => ({ response: { data: { detail }, status } })

test('códigos conocidos del identity-service → mensaje accionable', () => {
  assert.match(authErrorMessage(err({ error: 'invalid_credentials' })), /incorrectos/)
  assert.match(authErrorMessage(err({ error: 'account_locked' })), /bloqueada/i)
  assert.match(authErrorMessage(err({ error: 'weak_password' })), /8 caracteres/)
})

test('código desconocido cae al detalle string o al fallback', () => {
  assert.equal(authErrorMessage(err({ error: 'codigo_nuevo' })), 'Algo salió mal — intenta de nuevo')
  assert.equal(authErrorMessage(err('detalle libre del server')), 'detalle libre del server')
  assert.equal(authErrorMessage(new Error('red caída')), 'Algo salió mal — intenta de nuevo')
})

test('429 y 502 tienen mensaje propio aunque no haya detail', () => {
  assert.match(authErrorMessage(err(null, 429)), /Demasiados intentos/)
  assert.match(authErrorMessage(err(null, 502)), /no responde/)
})

test('tierFor: adaptadores con eventos nativos son tier native', () => {
  assert.equal(tierFor({ adapter: 'dahua' }), 'native')
  assert.equal(tierFor({ adapter: 'Hikvision' }), 'native')
  assert.equal(tierFor({ adapter: 'onvif' }), 'generic')
  assert.equal(tierFor({}), 'generic')
  assert.equal(tierFor(null), 'generic')
})
