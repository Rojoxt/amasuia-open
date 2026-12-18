import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

const page = readFileSync(new URL('../src/pages/MisIncidencias.jsx', import.meta.url), 'utf8')

test('el reporte manual muestra el identificador devuelto por el API', () => {
  assert.match(page, /setReportReceipt\(data\.incident_id\)/)
  assert.match(page, /\/mis-incidencias\/\$\{reportReceipt\}/)
  assert.doesNotMatch(page, /la central fue notificada/)
})
