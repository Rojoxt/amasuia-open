import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { reportSuspensionFromError } from '../src/lib/reportStanding.js'

const miCuenta = readFileSync(new URL('../src/pages/MiCuenta.jsx', import.meta.url), 'utf8')
const misIncidencias = readFileSync(new URL('../src/pages/MisIncidencias.jsx', import.meta.url), 'utf8')
const api = readFileSync(new URL('../src/services/api.js', import.meta.url), 'utf8')

test('extrae la suspensión estructurada de un 403 de reporte', () => {
  const detail = {
    error: 'reports_suspended',
    reason: 'abuso confirmado en reportes previos',
    reports_suspended_until: '2026-12-10T21:30:00+00:00',
  }
  assert.deepEqual(reportSuspensionFromError({
    response: { status: 403, data: { detail } },
  }), detail)
})

test('no confunde otros 403 del formulario con suspensión de reportes', () => {
  assert.equal(reportSuspensionFromError({
    response: { status: 403, data: { detail: 'verifica tu teléfono antes de reportar' } },
  }), null)
  assert.equal(reportSuspensionFromError(new Error('network')), null)
})

test('Mi Cuenta consulta y compone el estado discreto de reportes', () => {
  assert.match(api, /getMyReportStanding: \(\) => api\.get\('\/vigilancia\/me\/report-standing\/'\)/)
  assert.match(miCuenta, /ReportStandingPanel/)
  assert.match(miCuenta, /reportStanding=\{m\.reportStanding\}/)
})

test('el formulario de reporte muestra fecha de fin y vía de apelación', () => {
  assert.match(misIncidencias, /reportSuspensionFromError/)
  assert.match(misIncidencias, /reportSuspension/)
  assert.match(misIncidencias, /reports_suspended_until/)
  assert.match(misIncidencias, /Ver reportes y apelaciones/)
})
