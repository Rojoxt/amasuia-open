import assert from 'node:assert/strict'
import test from 'node:test'

// localStorage stub — e2e.js lo usa directo (useStore se guarda con
// `typeof window === 'undefined'` y queda inerte en node).
const store = new Map()
globalThis.localStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: (k) => store.delete(k),
  clear: () => store.clear(),
}

const sodium = (await import('libsodium-wrappers')).default
await sodium.ready

const e2e = await import('../src/lib/e2e.js')
const { default: useStore } = await import('../src/store/useStore.js')

const SEED_KEY = 'amasuia_e2e_seed'
const PRIV_KEY = 'amasuia_e2e_priv'
const ENC_KEY = 'amasuia_e2e_enc'

const reset = () => {
  e2e.lockE2E()
  store.clear()
}

test('storageStatus refleja none → legacy → protected', () => {
  reset()
  assert.equal(e2e.storageStatus(), 'none')
  store.set(SEED_KEY, 'aa'.repeat(32))
  assert.equal(e2e.storageStatus(), 'legacy')
  store.clear()
  store.set(ENC_KEY, '{}')
  assert.equal(e2e.storageStatus(), 'protected')
})

test('setupPassphrase genera seed, persiste SOLO cifrada y deja material en memoria', async () => {
  reset()
  await e2e.setupPassphrase('frase-secreta-1')
  const blob = JSON.parse(store.get(ENC_KEY))
  assert.equal(blob.v, 1)
  assert.equal(blob.kind, 'seed')
  assert.equal(blob.iter, 600_000)
  for (const field of ['salt', 'iv', 'ct']) assert.ok(blob[field], `falta ${field}`)
  assert.ok(!store.has(SEED_KEY) && !store.has(PRIV_KEY), 'no debe quedar plaintext')
  // Material en memoria → pubkey disponible sin interacción.
  const pub = await e2e.peekPubkey()
  assert.match(pub, /^[0-9a-f]{64}$/)
})

test('unlock con passphrase correcta restaura la MISMA pubkey (seed determinista)', async () => {
  reset()
  await e2e.setupPassphrase('frase-secreta-2')
  const pubBefore = await e2e.peekPubkey()
  e2e.lockE2E() // simula nueva sesión: memoria limpia, blob persiste
  assert.equal(await e2e.peekPubkey(), null, 'bloqueada → peek no revela ni pide')
  assert.ok(await e2e.unlock('frase-secreta-2'))
  assert.equal(await e2e.peekPubkey(), pubBefore)
})

test('unlock con passphrase incorrecta lanza error y no deja material', async () => {
  reset()
  await e2e.setupPassphrase('correcta')
  e2e.lockE2E()
  await assert.rejects(() => e2e.unlock('incorrecta'), /passphrase/i)
  assert.equal(await e2e.peekPubkey(), null)
})

test('migración: seed legacy en claro se envuelve cifrada y se borra el plaintext', async () => {
  reset()
  const seed = sodium.randombytes_buf(32)
  const seedHex = Array.from(seed).map(b => b.toString(16).padStart(2, '0')).join('')
  const expectedPub = sodium.crypto_box_seed_keypair(seed).publicKey
  store.set(SEED_KEY, seedHex)
  store.set(PRIV_KEY, 'bb'.repeat(32)) // el priv legacy manda
  assert.ok(await e2e.unlock('nueva-frase'))
  assert.ok(!store.has(SEED_KEY) && !store.has(PRIV_KEY))
  assert.ok(store.has(ENC_KEY))
  // kind 'priv' → pubkey = scalarmult_base(priv), no la seed
  const id = await e2e.identity({ interactive: false })
  const expectedPubFromPriv = sodium.crypto_scalarmult_base(Buffer.from('bb'.repeat(32), 'hex'))
  assert.equal(id.pubkeyHex, Buffer.from(expectedPubFromPriv).toString('hex'))
  void expectedPub
})

test('importPrivateKey valida formato y deriva pubkey X25519 correcta', async () => {
  reset()
  await assert.rejects(() => e2e.importPrivateKey('zz'.repeat(32)), /inválida/)
  await assert.rejects(() => e2e.importPrivateKey('abcd'), /inválida/)
  const kp = sodium.crypto_box_keypair()
  const privHex = Buffer.from(kp.privateKey).toString('hex')
  const pubHex = await e2e.importPrivateKey(privHex.toUpperCase()) // normaliza case
  assert.equal(pubHex, Buffer.from(kp.publicKey).toString('hex'))
})

test('logout en useStore limpia la material de memoria (lock-on-logout)', async () => {
  reset()
  await e2e.setupPassphrase('frase-logout')
  assert.ok(await e2e.peekPubkey())
  useStore.getState().setToken('tok')
  useStore.getState().setToken(null) // prev.token → null dispara lockE2E
  assert.equal(await e2e.peekPubkey(), null)
  // El blob cifrado sobrevive — la próxima sesión pide passphrase.
  assert.equal(e2e.storageStatus(), 'protected')
})

test('unwrapContentKey desenvuelve una SealedBox dirigida a la pubkey local', async () => {
  reset()
  await e2e.setupPassphrase('frase-unwrap')
  const pubHex = await e2e.peekPubkey()
  const contentKey = sodium.randombytes_buf(32)
  const wrapped = sodium.crypto_box_seal(contentKey, Buffer.from(pubHex, 'hex'))
  const wrappedHex = Buffer.from(wrapped).toString('hex')
  const got = await e2e.unwrapContentKey({ citizen: wrappedHex })
  assert.deepEqual(Buffer.from(got), Buffer.from(contentKey))
  // Label ausente → null sin pedir nada
  assert.equal(await e2e.unwrapContentKey({ police: wrappedHex }), null)
})

test('un navegador vinculado abre su envoltura y la lista queda firmada', async () => {
  reset()
  const owner = sodium.crypto_box_keypair()
  const device = sodium.crypto_box_keypair()
  const hex = value => Buffer.from(value).toString('hex')
  const ownerPubkey = await e2e.importPrivateKey(hex(owner.privateKey))
  const site = { id: 7, evidence_pubkey: ownerPubkey }
  const id = '01234567-0123-4123-8123-0123456789ab'
  const signed = await e2e.signEvidencePolicy(site, null, {
    add: { id, pubkey: hex(device.publicKey), expires: Date.now() + 60000 },
  })
  const payload = Buffer.from(signed.payload, 'base64')
  assert.ok(sodium.crypto_sign_verify_detached(
    Buffer.from(signed.signature, 'hex'), payload, Buffer.from(signed.authority, 'hex'),
  ))
  assert.deepEqual(JSON.parse(payload).devices, [{ id, pubkey: hex(device.publicKey) }])
  await assert.rejects(
    e2e.signEvidencePolicy(site, { ...signed, signature: '00'.repeat(64) }, { remove: id }),
    /firmada/,
  )
  const revoked = await e2e.signEvidencePolicy(site, signed, { remove: id })
  assert.equal(JSON.parse(Buffer.from(revoked.payload, 'base64')).revision, 2)
  assert.deepEqual(JSON.parse(Buffer.from(revoked.payload, 'base64')).devices, [])
  await e2e.importPrivateKey(hex(device.privateKey))
  const contentKey = sodium.randombytes_buf(32)
  const envelopes = {
    citizen: hex(sodium.crypto_box_seal(contentKey, owner.publicKey)),
    [`dev:${id}`]: hex(sodium.crypto_box_seal(contentKey, device.publicKey)),
  }
  assert.deepEqual(await e2e.unwrapContentKey(envelopes), contentKey)
  assert.equal(await e2e.unwrapContentKey(envelopes, 'citizen'), null)
})

test('evidencia retro distingue llave incompatible, descarga fallida y captura ilegible', async () => {
  reset()
  const local = sodium.crypto_box_keypair()
  const other = sodium.crypto_box_keypair()
  await e2e.importPrivateKey(Buffer.from(local.privateKey).toString('hex'))
  const key = sodium.randombytes_buf(32)
  const wrap = pub => ({ citizen: Buffer.from(sodium.crypto_box_seal(key, pub)).toString('hex') })
  const item = { event_id: 7, wrapped_keys: wrap(local.publicKey) }
  const api = { getRequestMedia: async () => { throw new Error('fetch failed') } }
  await assert.rejects(
    e2e.fetchDecryptedRequestMedia(api, 3, { ...item, wrapped_keys: wrap(other.publicKey) }, 'snapshot'),
    { code: 'key_mismatch' },
  )
  await assert.rejects(e2e.fetchDecryptedRequestMedia(api, 3, item, 'snapshot'), { code: 'download_failed' })
  api.getRequestMedia = async () => ({ data: new Blob([new Uint8Array(10)]) })
  await assert.rejects(e2e.fetchDecryptedRequestMedia(api, 3, item, 'snapshot'), { code: 'invalid_ciphertext' })
  const nonce = sodium.randombytes_buf(24)
  const plain = Uint8Array.of(1, 2, 3)
  api.getRequestMedia = async () => ({ data: new Blob([nonce, sodium.crypto_secretbox_easy(plain, nonce, key)]) })
  const url = await e2e.fetchDecryptedRequestMedia(api, 3, item, 'snapshot')
  try {
    assert.deepEqual(new Uint8Array(await (await fetch(url)).arrayBuffer()), plain)
  } finally {
    URL.revokeObjectURL(url)
  }
})

test('decryptBlob abre un SecretBox nonce(24)+ct', async () => {
  const key = sodium.randombytes_buf(32)
  const msg = new TextEncoder().encode('snapshot-jpeg-bytes')
  const nonce = sodium.randombytes_buf(24)
  const ct = sodium.crypto_secretbox_easy(msg, nonce, key)
  const blob = new Uint8Array([...nonce, ...ct])
  const plain = await e2e.decryptBlob(key, blob)
  assert.equal(new TextDecoder().decode(plain), 'snapshot-jpeg-bytes')
})

test('wrapKeyForGrantee re-envuelve la content-key a otra pubkey (access grants)', async () => {
  reset()
  await e2e.setupPassphrase('frase-grant')
  const pubHex = await e2e.peekPubkey()
  const contentKey = sodium.randombytes_buf(32)
  const wrappedHex = Buffer.from(
    sodium.crypto_box_seal(contentKey, Buffer.from(pubHex, 'hex')),
  ).toString('hex')
  const grantee = sodium.crypto_box_keypair()
  const outHex = await e2e.wrapKeyForGrantee(
    { citizen: wrappedHex },
    Buffer.from(grantee.publicKey).toString('hex'),
  )
  const opened = sodium.crypto_box_seal_open(
    Buffer.from(outHex, 'hex'), grantee.publicKey, grantee.privateKey,
  )
  assert.deepEqual(Buffer.from(opened), Buffer.from(contentKey))
})
