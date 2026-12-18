/** Cifrado E2E de evidencia (T34) — cliente.
 *
 * El ciudadano tiene un par X25519; la pubkey se publica en su sitio
 * (evidence_pubkey) y el edge cifra snapshot/clip con content-key
 * XSalsa20-Poly1305 envuelta por SealedBox. La nube solo ve
 * ciphertext — desenvolver y descifrar ocurre aquí, client-side.
 *
 * Custodia (spec E2E-CUSTODIA): la seed/privkey NUNCA persiste en
 * claro. En localStorage solo queda `amasuia_e2e_enc`, un blob
 * AES-GCM-256 bajo llave PBKDF2-SHA256(passphrase, 600k iters). La
 * material clave vive en memoria del módulo y se pide una vez por
 * sesión vía modal global (useE2EUnlock → E2EUnlockModal).
 * Migración: los keys legacy en claro (`_seed`/`_priv`) se envuelven
 * bajo la primera passphrase ingresada y se borran.
 */

import useE2EUnlock from './e2eUnlockStore.js'
import useStore from '../store/useStore.js'

const SEED_KEY = 'amasuia_e2e_seed'     // legacy plaintext — migrado a _enc
const IMPORTED_KEY = 'amasuia_e2e_priv' // legacy plaintext — migrado a _enc
const ENC_KEY = 'amasuia_e2e_enc'       // {kind,salt,iv,ct,iter} — cifrado
const KDF_ITERATIONS = 600_000

let _sodium = null
// Material clave en memoria: {kind:'seed'|'priv', hex} — nunca persiste.
let _material = null

// Import dinámico: libsodium pesa ~700 kB — solo se descarga cuando el
// usuario realmente abre evidencia cifrada, no al cargar la ruta.
async function s() {
  if (!_sodium) {
    const mod = await import('libsodium-wrappers')
    const sodium = mod.default || mod
    await sodium.ready
    _sodium = sodium
  }
  return _sodium
}

function hexToBytes(hex) {
  const out = new Uint8Array(hex.length / 2)
  for (let i = 0; i < out.length; i++) out[i] = parseInt(hex.substr(i * 2, 2), 16)
  return out
}
function bytesToHex(b) {
  return Array.from(b).map(x => x.toString(16).padStart(2, '0')).join('')
}
function bytesToB64(b) {
  return btoa(String.fromCharCode(...b))
}
function b64ToBytes(b64) {
  return Uint8Array.from(atob(b64), c => c.charCodeAt(0))
}

class BadPassphrase extends Error {}

async function _deriveAesKey(passphrase, saltBytes, iterations) {
  const base = await crypto.subtle.importKey(
    'raw', new TextEncoder().encode(passphrase), 'PBKDF2',
    false, ['deriveKey'],
  )
  return crypto.subtle.deriveKey(
    { name: 'PBKDF2', salt: saltBytes, iterations, hash: 'SHA-256' },
    base, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt'],
  )
}

/** Persiste la material clave cifrada bajo passphrase. */
async function _storeEnc(passphrase, material) {
  const salt = crypto.getRandomValues(new Uint8Array(16))
  const iv = crypto.getRandomValues(new Uint8Array(12))
  const key = await _deriveAesKey(passphrase, salt, KDF_ITERATIONS)
  const ct = new Uint8Array(
    await crypto.subtle.encrypt(
      { name: 'AES-GCM', iv }, key, new TextEncoder().encode(material.hex),
    ),
  )
  localStorage.setItem(ENC_KEY, JSON.stringify({
    v: 1, kind: material.kind,
    salt: bytesToB64(salt), iv: bytesToB64(iv), ct: bytesToB64(ct),
    iter: KDF_ITERATIONS,
  }))
}

/** Estado del almacén local sin tocar la passphrase. */
export function storageStatus() {
  if (localStorage.getItem(ENC_KEY)) return 'protected'
  if (localStorage.getItem(SEED_KEY) || localStorage.getItem(IMPORTED_KEY)) return 'legacy'
  return 'none'
}

/** Desbloquea con passphrase: descifra el blob, o migra los keys
 * legacy a cifrado bajo esa passphrase. Devuelve true si quedó
 * material en memoria. Lanza BadPassphrase si el blob no descifra. */
export async function unlock(passphrase) {
  const enc = localStorage.getItem(ENC_KEY)
  if (enc) {
    try {
      const blob = JSON.parse(enc)
      const key = await _deriveAesKey(
        passphrase, b64ToBytes(blob.salt), blob.iter || KDF_ITERATIONS,
      )
      const pt = await crypto.subtle.decrypt(
        { name: 'AES-GCM', iv: b64ToBytes(blob.iv) }, key,
        b64ToBytes(blob.ct),
      )
      _material = { kind: blob.kind, hex: new TextDecoder().decode(pt) }
      return true
    } catch (e) {
      if (e instanceof BadPassphrase) throw e
      throw new BadPassphrase('passphrase incorrecta')
    }
  }
  // Migración desde plaintext legacy.
  const priv = localStorage.getItem(IMPORTED_KEY)
  const seed = localStorage.getItem(SEED_KEY)
  if (!priv && !seed) return false
  _material = priv ? { kind: 'priv', hex: priv } : { kind: 'seed', hex: seed }
  await _storeEnc(passphrase, _material)
  localStorage.removeItem(SEED_KEY)
  localStorage.removeItem(IMPORTED_KEY)
  return true
}

/** Alta de passphrase cuando NO existe blob cifrado (activación de
 * E2E, primer protegido): genera la seed si no hay material, o migra
 * los keys legacy en claro. Si ya hay blob, usar identity()/unlock(). */
export async function setupPassphrase(passphrase) {
  if (_material) {
    await _storeEnc(passphrase, _material)
  } else if (!localStorage.getItem(IMPORTED_KEY) && !localStorage.getItem(SEED_KEY)) {
    const so = await s()
    _material = { kind: 'seed', hex: bytesToHex(so.randombytes_buf(32)) }
    await _storeEnc(passphrase, _material)
  } else {
    // Legacy en claro → migra bajo la passphrase nueva.
    await unlock(passphrase)
  }
  localStorage.removeItem(SEED_KEY)
  localStorage.removeItem(IMPORTED_KEY)
}

/** Persiste la material actualmente en memoria bajo una passphrase —
 * post-importación o post-migración explícita. */
export async function persistMaterial(passphrase) {
  if (!_material) return
  await _storeEnc(passphrase, _material)
  localStorage.removeItem(SEED_KEY)
  localStorage.removeItem(IMPORTED_KEY)
}

/** Abre el modal pidiendo passphrase al usuario. opts.mode:
 * 'unlock' (default, desbloquear) | 'setup' (crear passphrase nueva,
 * con confirmación). Rechaza si el usuario cancela. */
export function requestPassphrase(opts = {}) {
  return useE2EUnlock.getState().ask(opts)
}

/** Borra la material clave de memoria — se llama en logout. */
export function lockE2E() {
  _material = null
}

// Logout (store) → la llave vuelve a pedirse; mismo patrón que
// useAssistant.claimOnLogin.
useStore.subscribe((state, prev) => {
  if (prev.token && !state.token) lockE2E()
})

/** Pide la passphrase al usuario (modal global) y desbloquea.
 * Reintenta tras passphrase incorrecta; lanza si el usuario cancela. */
async function _requestUnlock() {
  let error = null
  for (;;) {
    const pass = await useE2EUnlock.getState().ask({ error })
    try {
      if (await unlock(pass)) return
    } catch (e) {
      error = e instanceof BadPassphrase ? e.message : 'No se pudo desbloquear'
      continue
    }
    // unlock() devolvió false: no hay material local ni cifrado.
    return
  }
}

async function _ensureMaterial({ interactive = true } = {}) {
  if (_material) return _material
  if (!interactive || storageStatus() === 'none') return null
  await _requestUnlock()
  return _material
}

/** Par X25519 del ciudadano.
 * - kind 'priv': privkey importada (backup hex) — pubkey = scalarmult_base.
 * - kind 'seed': seed aleatoria → crypto_box_seed_keypair.
 * `interactive=false` no abre el modal: devuelve null si está bloqueada
 * o no hay llave local (checks de UI como keyMatches). */
export async function identity({ interactive = true } = {}) {
  const so = await s()
  const mat = await _ensureMaterial({ interactive })
  if (!mat) return null
  if (mat.kind === 'priv') {
    return {
      pubkeyHex: bytesToHex(so.crypto_scalarmult_base(hexToBytes(mat.hex))),
      privkeyHex: mat.hex,
    }
  }
  const kp = so.crypto_box_seed_keypair(hexToBytes(mat.hex))
  return { pubkeyHex: bytesToHex(kp.publicKey), privkeyHex: bytesToHex(kp.privateKey) }
}

export async function pubkeyHex(opts) {
  const id = await identity(opts)
  return id?.pubkeyHex ?? null
}

/** Pubkey local sin pedir passphrase — para mostrar "tu llave
 * coincide/no coincide" sin forzar el modal al entrar a la página. */
export async function peekPubkey() {
  return pubkeyHex({ interactive: false })
}

/** Importa una privkey X25519 (64 hex) — restaura la identidad del
 * respaldo descargado o de otra sesión. Queda protegida bajo la
 * passphrase del usuario (se pide si aún no hay sesión desbloqueada). */
export async function importPrivateKey(privkeyHex, passphrase) {
  const so = await s()
  const clean = (privkeyHex || '').trim().toLowerCase()
  if (!/^[0-9a-f]{64}$/.test(clean)) throw new Error('llave inválida')
  _material = { kind: 'priv', hex: clean }
  if (passphrase) await _storeEnc(passphrase, _material)
  return bytesToHex(so.crypto_scalarmult_base(hexToBytes(clean)))
}

/** Kit de emergencia descargable (spec E2E-MULTIDISPOSITIVO): es el
 * mecanismo de catástrofe — «si pierdes todos tus equipos a la vez».
 * La descarga marca `amasuia_e2e_kit_downloaded`: es la única señal
 * client-side de que el usuario tuvo el kit en sus manos (no podemos
 * saber dónde lo guardó — el aviso de fragilidad usa esta marca). */
export async function downloadKeyBackup() {
  const id = await identity()
  if (!id) return // sin llave local o usuario canceló el desbloqueo
  const { privkeyHex, pubkeyHex: pub } = id
  const { buildKitText } = await import('./emergencyKit.js')
  const blob = new Blob(
    [buildKitText({ privkeyHex, pubkeyHex: pub })],
    { type: 'text/plain' },
  )
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = 'amasuia-e2e-kit-de-emergencia.txt'
  a.click()
  URL.revokeObjectURL(a.href)
  try { localStorage.setItem('amasuia_e2e_kit_downloaded', '1') } catch { /* modo privado */ }
}

/** Desenvuelve la content-key de un evento con la privkey local.
 * wrapped_keys = {etiqueta: sealedbox_hex}; devuelve Uint8Array(32),
 * o null si no hay llave desbloqueada / el usuario cancela. */
export async function unwrapContentKey(wrappedKeys, label) {
  const labels = label ? [label] : [
    'citizen',
    ...Object.keys(wrappedKeys || {}).filter(key => key.startsWith('dev:')).slice(0, 5),
  ]
  const envelopes = labels.map(key => wrappedKeys?.[key]).filter(Boolean)
  if (!envelopes.length) return null
  let id
  try {
    id = await identity()
  } catch {
    return null // usuario canceló el desbloqueo
  }
  if (!id) return null
  const so = await s()
  const pk = hexToBytes(id.pubkeyHex)
  const sk = hexToBytes(id.privkeyHex)
  for (const wrapped of envelopes) {
    if (typeof wrapped !== 'string' || !/^[0-9a-f]{160}$/i.test(wrapped)) continue
    try {
      const key = so.crypto_box_seal_open(hexToBytes(wrapped), pk, sk)
      if (key) return key
    } catch {
      continue
    }
  }
  return null
}

export async function signEvidencePolicy(site, previous, change) {
  const id = await identity()
  if (!id || id.pubkeyHex !== site.evidence_pubkey) {
    throw new Error('Autoriza el equipo desde el navegador con la llave original del sitio.')
  }
  const so = await s()
  const context = new TextEncoder().encode(`amasuia-evidence-authority-v1|${site.id}`)
  const secret = hexToBytes(id.privkeyHex)
  const seed = so.crypto_generichash(32, context, secret)
  so.memzero(secret)
  const signer = so.crypto_sign_seed_keypair(seed)
  so.memzero(seed)
  try {
    const authority = bytesToHex(signer.publicKey)
    let revision = 1
    let devices = []
    if (previous) {
      const raw = b64ToBytes(previous.payload)
      const valid = previous.authority === authority &&
        so.crypto_sign_verify_detached(hexToBytes(previous.signature), raw, signer.publicKey)
      if (!valid) throw new Error('La lista recibida no está firmada por este navegador.')
      const saved = JSON.parse(new TextDecoder().decode(raw))
      if (saved.type !== 'amasuia-evidence-recipients-v1' ||
          saved.site_id !== Number(site.id) || saved.citizen !== id.pubkeyHex ||
          !Number.isSafeInteger(saved.revision) || !Array.isArray(saved.devices)) {
        throw new Error('La lista recibida no corresponde a este sitio.')
      }
      if (!change) return previous
      revision = saved.revision + 1
      devices = saved.devices
    }
    if (change?.add) {
      if (change.add.expires <= Date.now()) throw new Error('El código de vinculación venció.')
      if (devices.some(device => device.id === change.add.id)) {
        throw new Error('Esta solicitud ya fue autorizada.')
      }
      devices = [...devices, { id: change.add.id, pubkey: change.add.pubkey }]
    }
    if (change?.remove) devices = devices.filter(device => device.id !== change.remove)
    if (devices.length > 5) throw new Error('El sitio ya tiene cinco equipos vinculados.')
    const payload = new TextEncoder().encode(JSON.stringify({
      type: 'amasuia-evidence-recipients-v1',
      site_id: Number(site.id),
      revision,
      citizen: id.pubkeyHex,
      devices,
    }))
    const signature = so.crypto_sign_detached(payload, signer.privateKey)
    return { authority, payload: bytesToB64(payload), signature: bytesToHex(signature) }
  } finally {
    so.memzero(signer.privateKey)
  }
}

/** Descifra un blob XSalsa20-Poly1305 (SecretBox: nonce(24)+ct). */
export async function decryptBlob(contentKey, blobBytes) {
  const so = await s()
  const nonce = blobBytes.slice(0, 24)
  const ct = blobBytes.slice(24)
  return so.crypto_secretbox_open_easy(ct, nonce, contentKey) || null
}

/** Re-envuelve la content-key de un evento a la pubkey de un grantee
 * (access_grants T34): desenvuelve con privkey local → SealedBox a la
 * pubkey destino. Devuelve hex para POST /grants/. */
export async function wrapKeyForGrantee(wrappedKeys, granteePubkeyHex, label = 'citizen') {
  const so = await s()
  const contentKey = await unwrapContentKey(wrappedKeys, label)
  if (!contentKey) return null
  const wrapped = so.crypto_box_seal(contentKey, hexToBytes(granteePubkeyHex))
  return bytesToHex(wrapped)
}

/** Fetch + descifrado de un medio de evento → objectURL listo para
 * <img>/<video>, o null si no se pudo desenvolver/descifrar. */
export async function fetchDecryptedMedia(api, event, kind) {
  const key = await unwrapContentKey(event.wrapped_keys)
  if (!key) return null
  const r = await api.getEventMedia(event.id, kind)
  const cipher = new Uint8Array(await r.data.arrayBuffer())
  const plain = await decryptBlob(key, cipher)
  if (!plain) return null
  const mime = kind === 'snapshot' || kind === 'thumb' ? 'image/jpeg' : 'video/mp4'
  return URL.createObjectURL(new Blob([plain], { type: mime }))
}

/** Variante para matches de búsqueda vecinal (R51): el blob se descarga
 * por la ruta de la solicitud (el reporter no es dueño del evento) y
 * se desenvuelve con la privkey del ciudadano — la evidencia se selló
 * para él al crearse la búsqueda. */
export async function fetchDecryptedRequestMedia(api, requestId, item, kind) {
  const mediaError = code => Object.assign(new Error(code), { code })
  const wrapped = item.wrapped_keys?.citizen
  if (typeof wrapped !== 'string' || !/^[0-9a-f]{160}$/i.test(wrapped)) {
    throw mediaError('invalid_envelope')
  }
  const recipient = await identity().catch(() => null)
  if (!recipient) throw mediaError('key_locked')
  const key = await unwrapContentKey(item.wrapped_keys, 'citizen')
  if (!key) throw mediaError('key_mismatch')
  let cipher
  try {
    const r = await api.getRequestMedia(requestId, item.event_id, kind)
    cipher = new Uint8Array(await r.data.arrayBuffer())
  } catch {
    throw mediaError('download_failed')
  }
  const plain = await decryptBlob(key, cipher).catch(() => null)
  if (!plain) throw mediaError('invalid_ciphertext')
  const mime = kind === 'snapshot' ? 'image/jpeg' : 'video/mp4'
  return URL.createObjectURL(new Blob([plain], { type: mime }))
}
