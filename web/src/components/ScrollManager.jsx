import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'

// Higiene SPA de scroll que hoy no existía porque todos los anchors
// eran <a href> planos (recarga completa — el browser hacía el trabajo):
//
// 1. Con hash (#features, #tiempo-real): scrollea al elemento con
//    reintentos — las páginas lazy renderizan su contenido después de
//    que el browser intentaría el salto nativo, por eso los deep-links
//    del footer nunca scrolleaban.
// 2. Sin hash: vuelve arriba al cambiar de página — react-router no
//    resetea el scroll y el usuario aterrizaba a media página.
const ScrollManager = () => {
  const { pathname, hash } = useLocation()

  useEffect(() => {
    if (!hash) {
      window.scrollTo(0, 0)
      return
    }

    const id = hash.slice(1)
    let attempts = 0
    let timer

    const tryScroll = () => {
      const el = document.getElementById(id)
      if (el) {
        el.scrollIntoView({
          behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches
            ? 'auto'
            : 'smooth',
          block: 'start',
        })
        return
      }
      // El contenido lazy puede tardar ~1s en existir — reintenta
      // hasta 4s antes de rendirse.
      attempts += 1
      if (attempts < 40) timer = setTimeout(tryScroll, 100)
    }

    timer = setTimeout(tryScroll, 50)
    return () => clearTimeout(timer)
  }, [pathname, hash])

  return null
}

export default ScrollManager
