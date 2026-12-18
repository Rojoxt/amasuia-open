import { useEffect, useMemo, useState, useSyncExternalStore } from 'react'
import es from './es'
import en from './en'
import ru from './ru'

const TRANSLATIONS = {
  es,
  en,
  ru,
}

export const LANGUAGES = [
  { code: 'es', label: 'ES', name: 'Español' },
  { code: 'en', label: 'EN', name: 'English' },
  { code: 'ru', label: 'RU', name: 'Русский' },
]

// Fallback por namespace: si un idioma no tiene una sección (p.ej.
// en.careers), cae al español en vez de devolver undefined → crash.
function withFallback(dict) {
  const out = { ...es, ...dict }
  for (const ns of Object.keys(es)) {
    if (dict[ns] && es[ns] && typeof dict[ns] === 'object' && typeof es[ns] === 'object' && !Array.isArray(dict[ns])) {
      out[ns] = { ...es[ns], ...dict[ns] }
    }
  }
  return out
}

// Los namespaces lazy se registran DESPUES del primer render: sin
// invalidación, el useMemo de useTranslations devolvía el dict viejo
// y `t` quedaba undefined para siempre (pantalla negra en
// /lanzamiento y /api-docs). El contador + listeners fuerzan el
// recompute en todos los consumidores.
let nsVersion = 0
const nsListeners = new Set()
const subscribeNs = (cb) => {
  nsListeners.add(cb)
  return () => nsListeners.delete(cb)
}
const getNsVersion = () => nsVersion

export function useTranslations(language = 'es') {
  const version = useSyncExternalStore(subscribeNs, getNsVersion)
  return useMemo(() => {
    void version // invalidación: namespaces lazy registrados después
    return withFallback(TRANSLATIONS[language] || es)
  }, [language, version])
}

// Registro lazy de namespaces por página: muta el dict y notifica a
// los consumidores para que el siguiente render lo recoja. Permite
// que el copy de una página viva en su chunk lazy en vez del bundle
// eager.
export function registerNamespace(lang, ns, data) {
  TRANSLATIONS[lang][ns] = data
  nsVersion += 1
  nsListeners.forEach((l) => l())
}

// Hook: carga y registra un namespace lazy. Devuelve true cuando el
// dict ya tiene el namespace (los componentes pueden renderizar).
// `loader` debe ser estable (definirla a nivel módulo).
export function useLazyNamespace(ns, loader) {
  const [ready, setReady] = useState(() => !!TRANSLATIONS.es[ns])
  useEffect(() => {
    if (ready) return
    let alive = true
    loader().then((mod) => {
      const dicts = mod.default || mod
      for (const lang of Object.keys(dicts)) {
        registerNamespace(lang, ns, dicts[lang])
      }
      if (alive) setReady(true)
    })
    return () => { alive = false }
  }, [ns, ready, loader])
  return ready
}

export const SUPPORTED_TRANSLATION_LANGS = Object.keys(TRANSLATIONS)

export default TRANSLATIONS
