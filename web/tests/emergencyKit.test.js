import assert from 'node:assert/strict'
import test from 'node:test'

const kit = await import('../src/lib/emergencyKit.js')

const PRIV = 'ab'.repeat(32)
const PUB = 'cd'.repeat(32)

test('buildKitText incluye la privkey, la pubkey de verificación e instrucciones de restauración', () => {
  const text = kit.buildKitText({ privkeyHex: PRIV, pubkeyHex: PUB })
  assert.ok(text.includes(PRIV), 'debe contener la privkey')
  assert.ok(text.includes(PUB), 'debe contener la pubkey para verificar la restauración')
  assert.match(text, /importar/i, 'instrucciones de restauración')
})

test('buildKitText usa lenguaje de catástrofe y advierte no compartirla', () => {
  const text = kit.buildKitText({ privkeyHex: PRIV, pubkeyHex: PUB })
  assert.match(text, /pierdes todos tus equipos/i)
  assert.match(text, /no la compartas/i)
  assert.match(text, /irrecuperable/i)
})

test('buildKitText rechaza llaves malformadas en lugar de emitir un kit inválido', () => {
  assert.throws(() => kit.buildKitText({ privkeyHex: 'zz', pubkeyHex: PUB }))
  assert.throws(() => kit.buildKitText({ privkeyHex: PRIV, pubkeyHex: 'x' }))
})

test('assessFragility: sin E2E activo no hay nada que advertir', () => {
  const r = kit.assessFragility({
    siteHasE2E: false, keyMatches: null, kitDownloaded: false, otherDevices: 0,
  })
  assert.equal(r.fragile, false)
})

test('assessFragility: llave local que no coincide no es evaluable aquí', () => {
  const r = kit.assessFragility({
    siteHasE2E: true, keyMatches: false, kitDownloaded: false, otherDevices: 0,
  })
  assert.equal(r.fragile, false)
})

test('assessFragility: única copia sin kit ni otros dispositivos es frágil', () => {
  const r = kit.assessFragility({
    siteHasE2E: true, keyMatches: true, kitDownloaded: false, otherDevices: 0,
  })
  assert.equal(r.fragile, true)
  assert.match(r.reason, /solo existe en este navegador/i)
})

test('assessFragility: kit descargado protege aunque no haya otros dispositivos', () => {
  const r = kit.assessFragility({
    siteHasE2E: true, keyMatches: true, kitDownloaded: true, otherDevices: 0,
  })
  assert.equal(r.fragile, false)
})

test('assessFragility: otro dispositivo autorizado protege aunque no haya kit', () => {
  const r = kit.assessFragility({
    siteHasE2E: true, keyMatches: true, kitDownloaded: false, otherDevices: 1,
  })
  assert.equal(r.fragile, false)
})

test('assessFragility: sin llave local no es evaluable (null)', () => {
  const r = kit.assessFragility({
    siteHasE2E: true, keyMatches: null, kitDownloaded: false, otherDevices: 0,
  })
  assert.equal(r.fragile, false)
})
