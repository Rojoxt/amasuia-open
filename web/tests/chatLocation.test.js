import assert from 'node:assert/strict'
import test from 'node:test'
import { chatLocationLabel, describeChatLocation } from '../src/lib/chatLocation.js'

const pin = { lat: -12.119523, lon: -77.034107, label: 'Distrito, Lima' }

test('el pin usa una etiqueta y admite ubicaciones antiguas sin nombre', () => {
  assert.equal(chatLocationLabel(pin), 'Distrito, Lima')
  assert.equal(chatLocationLabel({ ...pin, label: null }), 'Ubicación compartida')
})

test('solo sustituye coordenadas que corresponden a ubicaciones compartidas', () => {
  assert.equal(
    describeChatLocation('Ubicación: -12.119523, -77.034107 y otro punto -12.00, -76.00', [pin]),
    'Ubicación: Distrito, Lima y otro punto -12.00, -76.00',
  )
  assert.equal(describeChatLocation('(-12.11952,-77.03411)', [pin]), '(Distrito, Lima)')
  assert.equal(describeChatLocation(' -12.119523,-77.034107 ', [{ ...pin, label: null }]), ' Ubicación compartida ')
})
