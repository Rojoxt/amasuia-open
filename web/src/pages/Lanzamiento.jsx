import { useEffect } from 'react'
import useStore from '../store/useStore'
import { useTranslations, useLazyNamespace } from '../lib/translations'

// Copy de la página en chunk lazy — no infla el bundle de la landing.
const loadLanzamiento = () => import('../lib/translations/lanzamiento')

import LaunchHeader from '../components/lanzamiento/LaunchHeader'
import LaunchHero from '../components/lanzamiento/LaunchHero'
import LaunchEvent from '../components/lanzamiento/LaunchEvent'
import LaunchStory from '../components/lanzamiento/LaunchStory'
import LaunchSilos from '../components/lanzamiento/LaunchSilos'
import LaunchWorld from '../components/lanzamiento/LaunchWorld'
import LaunchPillars from '../components/lanzamiento/LaunchPillars'
import LaunchArchitecture from '../components/lanzamiento/LaunchArchitecture'
import LaunchPipeline from '../components/lanzamiento/LaunchPipeline'
import LaunchChain from '../components/lanzamiento/LaunchChain'
import LaunchZeroAccess from '../components/lanzamiento/LaunchZeroAccess'
import LaunchLimits from '../components/lanzamiento/LaunchLimits'
import LaunchOpen from '../components/lanzamiento/LaunchOpen'
import LaunchNumbers from '../components/lanzamiento/LaunchNumbers'
import LaunchFamily from '../components/lanzamiento/LaunchFamily'
import LaunchClose from '../components/lanzamiento/LaunchClose'

// /lanzamiento — la presentación del piloto como scrollytelling.
// Sustituye el deck de slides: el orador scrollea en el escenario y la
// URL queda compartible para la prensa. Todo el contenido vive en el
// namespace `lanzamiento` de las traducciones (es; en/ru → fallback es).
const Lanzamiento = () => {
  const { language } = useStore()
  const ready = useLazyNamespace('lanzamiento', loadLanzamiento)
  const t = useTranslations(language).lanzamiento

  // SEO/compartible: título + descripción al entrar (se restaura al salir)
  useEffect(() => {
    if (!t) return
    const prevTitle = document.title
    const desc = document.querySelector('meta[name="description"]')
    const prevDesc = desc?.getAttribute('content')
    document.title = `AmasuIA — ${t.kicker}`
    desc?.setAttribute('content', t.hero.subtitle)
    return () => {
      document.title = prevTitle
      if (desc && prevDesc) desc.setAttribute('content', prevDesc)
    }
  }, [t])

  if (!ready || !t) return <div className="min-h-screen bg-canvas" />

  return (
    <div className="relative bg-canvas text-white min-h-screen">
      <LaunchHeader backLabel={t.back} kicker={t.kicker} to="/" />

      <LaunchHero language={language} />
      <LaunchEvent language={language} />
      <LaunchStory language={language} />
      <LaunchSilos language={language} />
      <LaunchWorld language={language} />
      <LaunchPillars language={language} />
      <LaunchArchitecture language={language} />
      <LaunchPipeline language={language} />
      <LaunchChain language={language} />
      <LaunchZeroAccess language={language} />
      <LaunchLimits language={language} />
      <LaunchOpen language={language} />
      <LaunchNumbers language={language} />
      <LaunchFamily language={language} />
      <LaunchClose language={language} />
    </div>
  )
}

export default Lanzamiento
