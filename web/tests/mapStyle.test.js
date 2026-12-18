import assert from 'node:assert/strict'
import test from 'node:test'
import {
  getMapStyle,
  setMapStyle,
  mapStyleKey,
  MAP_STYLE_DEFAULT,
} from '../src/lib/mapStyle.js'

function withStorage(fn) {
  const store = new Map()
  const prev = globalThis.localStorage
  globalThis.localStorage = {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k),
  }
  try {
    fn(store)
  } finally {
    if (prev === undefined) delete globalThis.localStorage
    else globalThis.localStorage = prev
  }
}

test('default por superficie cuando no hay preferencia', () => {
  assert.equal(getMapStyle('dashboard'), 'actual')
  assert.equal(getMapStyle('camaras'), 'satelite')
})

test('round-trip persiste y separa superficies', () => {
  withStorage(() => {
    assert.equal(setMapStyle('dashboard', 'google'), true)
    assert.equal(getMapStyle('dashboard'), 'google')
    assert.equal(getMapStyle('camaras'), 'satelite')
  })
})

test('valor inválido no se guarda y el guardado cae al default', () => {
  withStorage((store) => {
    assert.equal(setMapStyle('dashboard', 'retro'), false)
    store.set(mapStyleKey('dashboard'), 'retro')
    assert.equal(getMapStyle('dashboard'), MAP_STYLE_DEFAULT.dashboard)
  })
})
