import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

const app = readFileSync(new URL('../src/App.jsx', import.meta.url), 'utf8')
const alertas = readFileSync(new URL('../src/pages/Alertas.jsx', import.meta.url), 'utf8')
const boundary = readFileSync(new URL('../src/components/ErrorBoundary.jsx', import.meta.url), 'utf8')

test('/mi-cuenta es el canonical y /micuenta solo existe como redirect legacy', () => {
  assert.match(app, /path="\/mi-cuenta"/)
  assert.match(app, /path="\/micuenta"[^\n]*Navigate to="\/mi-cuenta"/)
  assert.doesNotMatch(alertas, /navigate\('\/micuenta'\)/)
  assert.match(alertas, /navigate\('\/mi-cuenta'\)/)
})

test('las rutas desconocidas renderizan una vista 404 controlada', () => {
  assert.match(app, /path="\*"/)
  assert.match(app, /NotFound/)
})

test('el boundary de errores inesperados identifica el fallo como 500', () => {
  assert.match(boundary, /500/)
  assert.match(boundary, /ErrorPage/)
})
