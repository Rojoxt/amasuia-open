import assert from 'node:assert/strict'
import { test } from 'node:test'

import {
  encodeLink, evidenceLinkDestination, parseLink, readPastedEvidenceLink,
} from '../src/lib/e2eLink.js'

const now = 1230000
const request = {
  siteId: 7,
  id: '01234567-0123-4123-8123-0123456789ab',
  pubkey: 'ab'.repeat(32),
  expires: now + 300000,
}

test('QR round trips only for its site and validity window', () => {
  const encoded = encodeLink(request)
  assert.deepEqual(parseLink(encoded, 7, now), request)
  assert.equal(parseLink(encoded, 8, now), null)
  assert.equal(parseLink(encoded, 7, request.expires), null)
  assert.equal(parseLink(encodeLink({ ...request, pubkey: 'x' }), 7, now), null)
  assert.equal(parseLink('#otro', 7, now), null)
})

test('login can resume only a current QR on the local configuration route', () => {
  const encoded = encodeLink(request)
  assert.equal(evidenceLinkDestination(encoded, now), `/configuracion${encoded}`)
  assert.equal(evidenceLinkDestination(encoded, request.expires), null)
  assert.equal(evidenceLinkDestination('#https://example.com', now), null)
  assert.equal(evidenceLinkDestination(encodeLink({ ...request, siteId: 0 }), now), null)
})

test('the original laptop accepts only a current portal link for the same site', () => {
  const origin = 'https://portal.example'
  const fragment = encodeLink(request)
  const link = `${origin}/configuracion${fragment}`
  assert.equal(readPastedEvidenceLink(` ${link} `, origin, 7, now), fragment)
  assert.equal(readPastedEvidenceLink(link, origin, 8, now), null)
  assert.equal(readPastedEvidenceLink(link, origin, 7, request.expires), null)
  assert.equal(readPastedEvidenceLink(`https://other.example/configuracion${fragment}`, origin, 7, now), null)
  assert.equal(readPastedEvidenceLink(`${origin}/otra-ruta${fragment}`, origin, 7, now), null)
})

test('readScannedLink acepta URL completa, fragmento desnudo y rechaza el resto', async () => {
  const { readScannedLink } = await import('../src/lib/e2eLink.js')
  const origin = 'https://portal.example'
  const fragment = encodeLink(request)
  const link = `${origin}/configuracion${fragment}`
  // la cámara del navegador devuelve exactamente lo que codifica el QR
  assert.equal(readScannedLink(link, origin, 7, now), fragment)
  // tolerante a fragmento desnudo pegado de otra fuente
  assert.equal(readScannedLink(fragment, origin, 7, now), fragment)
  assert.equal(readScannedLink(`  ${fragment}  `, origin, 7, now), fragment)
  // rechazos: origen ajeno, expirado, sitio distinto, basura
  assert.equal(readScannedLink(`https://evil.example/configuracion${fragment}`, origin, 7, now), null)
  assert.equal(readScannedLink(link, origin, 7, request.expires), null)
  assert.equal(readScannedLink(link, origin, 8, now), null)
  assert.equal(readScannedLink('texto cualquiera', origin, 7, now), null)
  assert.equal(readScannedLink('', origin, 7, now), null)
})
