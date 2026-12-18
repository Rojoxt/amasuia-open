import { decodeJwt } from './jwt.js'

export const ACTIVE_KEY = 'amasuia_chat_active'

export function ownerKeyForActor(token, deviceId) {
  if (!token) return `dev:${deviceId}`
  const claims = decodeJwt(token)
  return `user:${claims?.sub || 'unknown'}`
}

export function activeStorageKey(ownerKey) {
  return `${ACTIVE_KEY}:${ownerKey}`
}

export function readActiveSession(storage, ownerKey) {
  const key = activeStorageKey(ownerKey)
  const direct = storage.getItem(key)
  if (direct) return direct
  if (!ownerKey.startsWith('dev:')) return null
  const legacy = storage.getItem(ACTIVE_KEY)
  if (!legacy) return null
  storage.setItem(key, legacy)
  storage.removeItem(ACTIVE_KEY)
  return legacy
}

export function writeActiveSession(storage, ownerKey, id) {
  const key = activeStorageKey(ownerKey)
  if (id) storage.setItem(key, id)
  else storage.removeItem(key)
}
