import assert from 'node:assert/strict'
import test from 'node:test'
import { suggestPrompts } from '../src/components/assistant/promptSuggestions.js'

const INITIAL = ['pregunta inicial A', 'pregunta inicial B']
const user = (content) => ({ role: 'user', content })
const asst = (content) => ({ role: 'assistant', content })

test('sin mensajes del usuario devuelve los prompts iniciales', () => {
  assert.deepEqual(suggestPrompts([], INITIAL), INITIAL)
  assert.deepEqual(suggestPrompts([asst('hola')], INITIAL), INITIAL)
})

test('extorsión sugiere denuncia PDF y compartir evidencia', () => {
  const prompts = suggestPrompts(
    [user('Me llegó un mensaje de extorsión por WhatsApp'), asst('…')],
    INITIAL
  )
  assert.ok(prompts.some((p) => p.toLowerCase().includes('pdf')))
  assert.ok(prompts.some((p) => p.toLowerCase().includes('evidencia')))
})

test('el mensaje más reciente manda sobre el anterior', () => {
  const prompts = suggestPrompts(
    [
      user('me extorsionan'),
      asst('…'),
      user('mi cámara graba pero los eventos no llegan'),
    ],
    INITIAL
  )
  assert.ok(prompts.some((p) => p.toLowerCase().includes('agente')))
})

test('tema desconocido cae en follow-ups genéricos', () => {
  const prompts = suggestPrompts([user('cuánto cuesta el servicio')], INITIAL)
  assert.notDeepEqual(prompts, INITIAL)
  assert.equal(prompts.length, 3)
})
