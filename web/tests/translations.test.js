import assert from 'node:assert/strict'
import test from 'node:test'
import es from '../src/lib/translations/es.js'
import en from '../src/lib/translations/en.js'
import ru from '../src/lib/translations/ru.js'
import lanzamiento from '../src/lib/translations/lanzamiento.js'

// Recorre el dict: { path → valor-hoja } (objetos bajan; arrays/strings
// son hojas). es es el fallback base (withFallback): en/ru pueden
// OMITIR keys o namespaces enteros y caer a español — eso es legal.
const leaves = (o, p = '', out = {}) => {
  for (const [k, v] of Object.entries(o)) {
    const path = p ? `${p}.${k}` : k
    if (v && typeof v === 'object' && !Array.isArray(v)) leaves(v, path, out)
    else out[path] = v
  }
  return out
}
const esFlat = leaves(es)

test('en/ru no tienen keys muertas: toda hoja traducida existe en es', () => {
  for (const [lang, dict] of [['en', en], ['ru', ru]]) {
    const dead = Object.keys(leaves(dict)).filter((k) => !(k in esFlat))
    assert.deepEqual(dead, [], `${lang} tiene keys que no existen en es: ${dead.join(', ')}`)
  }
})

test('arrays compartidos tienen la misma longitud en es/en/ru', () => {
  // Los arrays NO se fusionan en withFallback — una lista más corta en
  // en/ru significa entradas que faltan silenciosamente (bug real:
  // navbar.links divergía entre idiomas).
  for (const [lang, dict] of [['en', en], ['ru', ru]]) {
    const flat = leaves(dict)
    const bad = Object.entries(esFlat)
      .filter(([k, v]) => Array.isArray(v) && Array.isArray(flat[k]) && flat[k].length !== v.length)
      .map(([k, v]) => `${k} (es:${v.length} vs ${lang}:${flat[k].length})`)
    assert.deepEqual(bad, [], `arrays divergentes: ${bad.join(', ')}`)
  }
})

test('los namespaces clave existen en los 3 idiomas', () => {
  // Navbar/footer afectan a toda la app — su fallback silencioso a
  // español sería un bug visible para usuarios en/ru.
  for (const ns of ['navbar', 'footer', 'hero']) {
    assert.ok(en[ns], `en.${ns} falta`)
    assert.ok(ru[ns], `ru.${ns} falta`)
  }
  assert.equal(en.navbar.links.length, es.navbar.links.length)
  assert.equal(ru.navbar.links.length, es.navbar.links.length)
})

test('lanzamiento (namespace lazy) exporta dicts para es/en/ru', () => {
  for (const lang of ['es', 'en', 'ru']) {
    assert.ok(lanzamiento[lang], `lanzamiento.${lang} falta`)
  }
})
