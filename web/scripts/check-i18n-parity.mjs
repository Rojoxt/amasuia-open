/* eslint-env node */
// Chequeo de paridad i18n — falla (exit 1) si es/en/ru difieren
// estructuralmente. Corre en CI para que los gaps de traducción no
// vuelvan a ser invisibles (el fallback a español es silencioso).
//
// Compara:
//   1. Núcleo eager: es.js / en.js / ru.js — mismas rutas de claves
//      y misma longitud de arrays.
//   2. Namespaces lazy (casos, cronograma, lanzamiento): paridad
//      es/en/ru dentro de cada archivo.

import es from '../src/lib/translations/es.js'
import en from '../src/lib/translations/en.js'
import ru from '../src/lib/translations/ru.js'
import casos from '../src/lib/translations/casos.js'
import cronograma from '../src/lib/translations/cronograma.js'
import lanzamiento from '../src/lib/translations/lanzamiento.js'

const core = { es: es.default ?? es, en: en.default ?? en, ru: ru.default ?? ru }

// Rutas de claves: los arrays se representan como 'path[]' con su longitud.
function keyPaths(obj, prefix = '') {
  const out = []
  for (const [k, v] of Object.entries(obj)) {
    const p = prefix + k
    if (Array.isArray(v)) {
      out.push(`${p}[]:${v.length}`)
      v.forEach((item, i) => {
        if (item && typeof item === 'object') out.push(...keyPaths(item, `${p}[${i}].`))
      })
    } else if (v && typeof v === 'object') {
      out.push(...keyPaths(v, p + '.'))
    } else {
      out.push(p)
    }
  }
  return out.sort()
}

let failures = 0

function compare(langA, objA, langB, objB, label) {
  const a = keyPaths(objA)
  const b = keyPaths(objB)
  const onlyA = a.filter((k) => !b.includes(k))
  const onlyB = b.filter((k) => !a.includes(k))
  if (onlyA.length || onlyB.length) {
    failures++
    console.error(`✗ ${label}: ${langA} vs ${langB} — ${onlyA.length + onlyB.length} diferencias`)
    for (const k of onlyA.slice(0, 8)) console.error(`    solo en ${langA}: ${k}`)
    for (const k of onlyB.slice(0, 8)) console.error(`    solo en ${langB}: ${k}`)
    if (onlyA.length > 8 || onlyB.length > 8) console.error('    …')
  } else {
    console.log(`✓ ${label}: ${langA} == ${langB} (${a.length} claves)`)
  }
}

// 1. Núcleo
compare('es', core.es, 'en', core.en, 'core')
compare('es', core.es, 'ru', core.ru, 'core')

// 2. Lazy namespaces
for (const [name, mod] of Object.entries({ casos, cronograma, lanzamiento })) {
  const ns = mod.default ?? mod
  compare('es', ns.es, 'en', ns.en, name)
  compare('es', ns.es, 'ru', ns.ru, name)
}

if (failures) {
  console.error(`\n${failures} comparación(es) con gaps — traduce las claves faltantes antes de mergear`)
  process.exit(1)
}
console.log('\nParidad i18n total — sin gaps estructurales')
