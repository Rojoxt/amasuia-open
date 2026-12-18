import assert from 'node:assert/strict'
import test from 'node:test'
import { peruvianMobile, reportFromMessages } from '../src/lib/reportPhone.js'

test('el celular peruano acepta prefijo y no trunca números largos', () => {
  assert.equal(peruvianMobile('+51 900 000 000'), '900000000')
  assert.equal(peruvianMobile('900-000-000'), '900000000')
  assert.equal(peruvianMobile('9000000001'), '9000000001')
})

test('el formulario usa solo el folio de metadatos del usuario', () => {
  const report = { folio: 'WEB-123', status: 'preliminary' }
  const msg = { role: 'user', meta: { pre_report: report } }
  assert.equal(reportFromMessages([{ ...msg, role: 'assistant' }]), undefined)
  assert.deepEqual(reportFromMessages([{ role: 'user' }, msg]), report)
})
