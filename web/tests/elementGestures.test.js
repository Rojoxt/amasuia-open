import assert from 'node:assert/strict'
import test from 'node:test'
import { createMotionGesture } from '../src/lib/elementGestures.js'

function hand(x, y, angle = -Math.PI / 2) {
  const points = Array.from({ length: 21 }, () => ({ x, y }))
  points[9] = { x: x + 0.1 * Math.cos(angle), y: y + 0.1 * Math.sin(angle) }
  return points
}

test('agua requiere un giro y se puede hacer hacia ambos lados', () => {
  for (const direction of [-1, 1]) {
    const update = createMotionGesture('water')
    assert.equal(update([hand(0.5, 0.5, 0)], 0, 1).phase, 'ready')
    assert.equal(update([hand(0.6, 0.5, 0)], 250, 1).phase, 'ready')
    assert.deepEqual(update([hand(0.6, 0.5, direction)], 500, 1).origin, { x: 0.6, y: 0.5 })
    assert.equal(update([hand(0.6, 0.5, 0)], 750, 1).phase, 'ready')
  }
})

test('aire exige subir una mano en cuadros consecutivos', () => {
  const update = createMotionGesture('air')
  update([hand(0.5, 0.65)], 0, 1)
  assert.equal(update([hand(0.5, 0.4)], 900, 1).phase, 'ready')
  update([hand(0.5, 0.7)], 1150, 1)
  assert.equal(update([hand(0.5, 0.42)], 1400, 1).phase, 'fire')
})

test('tierra requiere bajar ambas manos aunque cambie su orden de detección', () => {
  const update = createMotionGesture('earth')
  update([hand(0.3, 0.3), hand(0.7, 0.3)], 0, 1)
  assert.equal(update([hand(0.3, 0.55), hand(0.7, 0.3)], 250, 1).phase, 'ready')
  assert.deepEqual(update([hand(0.7, 0.55), hand(0.3, 0.55)], 500, 1).origin, { x: 0.5, y: 0.55 })
})

test('tierra detecta un movimiento proporcional al tamaño de las manos con una pérdida breve', () => {
  const update = createMotionGesture('earth')
  update([hand(0.35, 0.3), hand(0.65, 0.3)], 0, 1)
  assert.equal(update([], 250, 1).phase, 'ready')
  assert.equal(update([hand(0.35, 0.38), hand(0.65, 0.38)], 500, 1).phase, 'fire')
})

test('tierra no dispara por una sola mano ni después de una interrupción larga', () => {
  const update = createMotionGesture('earth')
  update([hand(0.35, 0.3), hand(0.65, 0.3)], 0, 1)
  assert.equal(update([hand(0.35, 0.5), hand(0.65, 0.3)], 250, 1).phase, 'ready')
  update([], 500, 1)
  assert.equal(update([hand(0.35, 0.55), hand(0.65, 0.55)], 1800, 1).phase, 'ready')
})
