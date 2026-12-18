import assert from 'node:assert/strict'
import test from 'node:test'
import { dwellState, dwellConfig, runBulk, COPY } from '../src/lib/cameraPatterns.js'

test('dwellState sin regla es inactivo con default 30s', () => {
  assert.deepEqual(dwellState([]), { active: false, seconds: 30 })
  assert.deepEqual(dwellState(null), { active: false, seconds: 30 })
})

test('dwellState lee duración y enabled de la regla', () => {
  const rules = [{ kind: 'dwell', config: { dwell_s: 60 }, enabled: true }]
  assert.deepEqual(dwellState(rules), { active: true, seconds: 60 })
  const off = [{ kind: 'dwell', config: {}, enabled: false }]
  assert.deepEqual(dwellState(off), { active: false, seconds: 30 })
})

test('dwellState ignora reglas de otro tipo', () => {
  const rules = [{ kind: 'classes', config: { classes: ['person'] }, enabled: true }]
  assert.deepEqual(dwellState(rules), { active: false, seconds: 30 })
})

test('dwellConfig construye el config del edge', () => {
  assert.deepEqual(dwellConfig(15), { dwell_s: 15 })
})

test('runBulk procesa todo en orden y reporta progreso', async () => {
  const order = []
  const progress = []
  const r = await runBulk([1, 2, 3], async (n) => {
    order.push(n)
  }, (done, total) => progress.push([done, total]))
  assert.deepEqual(order, [1, 2, 3])
  assert.deepEqual(progress, [[1, 3], [2, 3], [3, 3]])
  assert.equal(r.failed, 0)
  assert.equal(r.done, 3)
})

test('runBulk continúa tras errores y los colecciona', async () => {
  const r = await runBulk([1, 2, 3], async (n) => {
    if (n === 2) throw new Error('boom')
  })
  assert.equal(r.done, 3)
  assert.equal(r.failed, 1)
  assert.equal(r.errors[0].item, 2)
})

test('copy de toggles existe en lenguaje llano', () => {
  assert.ok(COPY.assist.title.length > 0)
  assert.ok(COPY.dwell.help.includes('permanece'))
})
