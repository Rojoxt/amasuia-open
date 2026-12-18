import assert from 'node:assert/strict'
import test from 'node:test'
import { createSeal } from '../src/lib/fireSeal.js'
import { jpegFrames } from '../src/lib/mjpeg.js'

function hands(gap) {
  return [-1, 1].map(sign => {
    const x = 0.5 + sign * gap / 2
    const hand = Array.from({ length: 21 }, () => ({ x, y: 0.4 }))
    hand[0] = { x, y: 0.6 }
    hand[9] = { x, y: 0.5 }
    return hand
  })
}
const close = hands(0.025)
const apart = hands(0.35)

test('el sello exige sostener los índices juntos y abrir, una sola vez', () => {
  const step = createSeal()
  assert.equal(step(apart, 1, 1).phase, 'ready')
  assert.equal(step(close, 100, 1).phase, 'charging')
  assert.equal(step(close, 800, 1).phase, 'armed')
  const shot = step(apart, 1000, 1)
  assert.equal(shot.phase, 'fire')
  assert.deepEqual(shot.origin, { x: 0.5, y: 0.4 })
  assert.equal(step(apart, 3600, 1).phase, 'ready')
})

test('interrumpir el seguimiento, soltar pronto o recibir fotogramas atrasados cancela el sello', () => {
  const step = createSeal()
  step(close, 10, 1)
  assert.equal(step(apart, 150, 1).phase, 'ready')
  step(close, 450, 1)
  step(close, 1150, 1)
  step([], 1400, 1)
  assert.equal(step(apart, 1500, 1).phase, 'ready')
  step(close, 1550, 1)
  step(close, 2250, 1)
  assert.equal(step(apart, 9900, 1).phase, 'ready')
})

test('MJPEG conserva bytes binarios, ignora keepalives y entrega el último JPEG', async () => {
  const encode = s => new TextEncoder().encode(s)
  const jpeg = Uint8Array.of(255, 216, 128, 142, ...encode('--frame'), 255, 217)
  const wire = Uint8Array.of(...encode('--frame\r\nContent-Type: text/plain\r\n\r\n\n--frame\r\nContent-Type: image/jpeg\r\nContent-Length: ' + jpeg.length + '\r\n\r\n'), ...jpeg, 13, 10)
  const reader = new ReadableStream({
    start(ctrl) {
      for (let i = 0; i < wire.length; i += 3) ctrl.enqueue(wire.slice(i, i + 3))
      ctrl.close()
    },
  }).getReader()
  const frames = []
  for await (const frame of jpegFrames(reader)) frames.push(frame)
  assert.deepEqual(frames, [jpeg])
})
