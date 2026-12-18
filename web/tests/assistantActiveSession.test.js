import assert from 'node:assert/strict'
import test from 'node:test'

import {
  ownerKeyForActor,
  readActiveSession,
  writeActiveSession,
} from '../src/lib/chatActiveSession.js'

const b64url = (obj) => Buffer.from(JSON.stringify(obj)).toString('base64url')
const jwt = (payload) => `${b64url({ alg: 'none' })}.${b64url(payload)}.sig`

function memoryStorage() {
  const data = new Map()
  return {
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => data.set(k, String(v)),
    removeItem: (k) => data.delete(k),
    dump: () => Object.fromEntries(data),
  }
}

test('ownerKeyForActor separa dispositivo anónimo y usuarios autenticados', () => {
  assert.equal(ownerKeyForActor(null, 'device-1'), 'dev:device-1')
  assert.equal(ownerKeyForActor(jwt({ sub: 'user-1' }), 'device-1'), 'user:user-1')
  assert.equal(ownerKeyForActor(jwt({ sub: 'user-2' }), 'device-1'), 'user:user-2')
})

test('la sesión activa se guarda aislada por actor', () => {
  const storage = memoryStorage()
  writeActiveSession(storage, 'dev:device-1', 'chat-dev')
  writeActiveSession(storage, 'user:user-1', 'chat-user-1')
  writeActiveSession(storage, 'user:user-2', 'chat-user-2')

  assert.equal(readActiveSession(storage, 'dev:device-1'), 'chat-dev')
  assert.equal(readActiveSession(storage, 'user:user-1'), 'chat-user-1')
  assert.equal(readActiveSession(storage, 'user:user-2'), 'chat-user-2')
})

test('borrar la sesión activa de un actor no toca la de otros', () => {
  const storage = memoryStorage()
  writeActiveSession(storage, 'dev:device-1', 'chat-dev')
  writeActiveSession(storage, 'user:user-1', 'chat-user-1')
  writeActiveSession(storage, 'user:user-1', null)

  assert.equal(readActiveSession(storage, 'user:user-1'), null)
  assert.equal(readActiveSession(storage, 'dev:device-1'), 'chat-dev')
})

test('la key legacy solo migra en contexto anónimo, nunca a un usuario logueado', () => {
  const storage = memoryStorage()
  storage.setItem('amasuia_chat_active', 'legacy-dev-chat')

  assert.equal(readActiveSession(storage, 'user:user-1'), null)
  assert.equal(storage.getItem('amasuia_chat_active'), 'legacy-dev-chat')

  assert.equal(readActiveSession(storage, 'dev:device-1'), 'legacy-dev-chat')
  assert.equal(storage.getItem('amasuia_chat_active'), null)
  assert.equal(readActiveSession(storage, 'user:user-1'), null)
})
