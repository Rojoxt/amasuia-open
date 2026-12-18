import { useEffect, useRef, useState } from 'react'
import { motion, useScroll, useTransform } from 'framer-motion'
import { Radio, Search, Milestone, ShieldCheck, Zap, KeyRound } from 'lucide-react'
import Navbar from '../components/Navbar'
import Footer from '../components/Footer'
import ClosingCta from '../components/ClosingCta'
import UseCaseArtwork from '../components/UseCaseArtwork'
import useStore from '../store/useStore'
import { useTranslations, useLazyNamespace } from '../lib/translations'

// Copy de la página en chunk lazy — mismo patrón que /cronograma.
const loadCasos = () => import('../lib/translations/casos')

function UseCaseCard({ item }) {
  return (
    <article className="shrink-0 w-[85vw] max-w-[520px] group rounded-2xl overflow-hidden border border-white/10 bg-surface/60 flex flex-col">
      <div className="aspect-[400/210] overflow-hidden">
        <UseCaseArtwork scene={item.art} color={item.color} />
      </div>
      <div className="p-6 flex flex-col gap-3 flex-1">
        <span
          className="self-start text-[11px] uppercase tracking-wider font-semibold px-2.5 py-1 rounded-full border"
          style={{ color: item.color, borderColor: `${item.color}55`, backgroundColor: `${item.color}14` }}
        >
          {item.tag}
        </span>
        <h3 className="text-xl font-semibold text-white">{item.title}</h3>
        <p className="text-sm text-gray-400 leading-relaxed">{item.description}</p>
      </div>
    </article>
  )
}

// Sección horizontal scrollytelling con dirección: la misma mecánica
// sticky + useScroll de Cronograma/HowItWorks, pero el signo del
// movimiento ES el mensaje — la red alerta hacia afuera (las cards
// llegan desde la derecha) y la investigación entra hacia adentro
// (las cards llegan desde la izquierda, en orden invertido para que
// la primera siga siendo la primera).
function DirectionalSection({ id, icon: Icon, title, intro, items, reverse = false }) {
  const containerRef = useRef(null)
  const wrapperRef = useRef(null)
  const trackRef = useRef(null)
  const [xRange, setXRange] = useState(0)

  const { scrollYProgress } = useScroll({
    target: containerRef,
    offset: ['start start', 'end end'],
  })
  const x = useTransform(scrollYProgress, (v) =>
    reverse ? -xRange + v * xRange : -v * xRange,
  )

  useEffect(() => {
    const measure = () => {
      if (!wrapperRef.current || !trackRef.current) return
      const overflow = trackRef.current.scrollWidth - wrapperRef.current.offsetWidth
      setXRange(Math.max(overflow, 0))
    }
    measure()
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
  }, [items.length])

  const ordered = reverse ? [...items].reverse() : items

  return (
    <section id={id} ref={containerRef} className="story relative scroll-mt-24" style={{ height: `${110 + items.length * 55}vh` }}>
      <div className="sticky top-0 h-dvh pt-24 flex flex-col justify-center overflow-hidden">
        <div className="max-w-6xl mx-auto w-full px-6 mb-8">
          <h2 className="flex items-center gap-3 text-2xl md:text-3xl font-bold">
            <span className="w-10 h-10 rounded-xl bg-linear-to-br from-primary-500 to-accent-500 flex items-center justify-center shrink-0">
              <Icon className="w-5 h-5 text-white" />
            </span>
            {title}
          </h2>
          <p className="mt-3 text-gray-400 leading-relaxed max-w-3xl text-sm md:text-base">{intro}</p>
        </div>
        <div ref={wrapperRef} className="max-w-5xl mx-auto w-full sm:px-6 overflow-visible">
          <motion.div ref={trackRef} style={{ x }} className="story-track flex gap-6 items-stretch w-max px-6 sm:px-0">
            {ordered.map((item) => (
              <UseCaseCard key={item.art} item={item} />
            ))}
          </motion.div>
        </div>
      </div>
    </section>
  )
}

// /casos-de-uso — la red es direccional: el scroll horizontal en
// direcciones opuestas comunica las dos direcciones sin leer una
// palabra.
const CasosDeUso = () => {
  const { language } = useStore()
  const ready = useLazyNamespace('casos', loadCasos)
  const t = useTranslations(language).casos

  if (!ready || !t) return <div className="min-h-screen bg-canvas" />

  return (
    <div className="min-h-screen bg-linear-to-br from-canvas via-surface to-canvas text-white">
      <Navbar />

      <header className="pt-32 pb-16 px-6">
        <div className="max-w-3xl mx-auto text-center">
          <span className="inline-flex items-center gap-2 px-4 py-1 rounded-full bg-white/5 border border-white/10 text-sm uppercase tracking-wide text-gray-300">
            <Zap className="w-4 h-4 text-primary-400" />
            {t.badge}
          </span>
          <h1 className="mt-6 text-4xl md:text-5xl font-bold leading-tight">{t.title}</h1>
          <p className="mt-5 text-lg text-gray-300 leading-relaxed">{t.description}</p>
        </div>
      </header>

      {/* La red alerta hacia afuera — movimiento derecha → izquierda */}
      <DirectionalSection
        id="tiempo-real"
        icon={Radio}
        title={t.realtimeTitle}
        intro={t.realtimeIntro}
        items={t.realtime}
      />

      {/* Tú investigas hacia adentro — movimiento izquierda → derecha */}
      <DirectionalSection
        id="investigacion"
        icon={Search}
        title={t.investigateTitle}
        intro={t.investigateIntro}
        items={t.investigate}
        reverse
      />

      {/* Próximas casuísticas — hoja de ruta tentativa */}
      <section id="futuro" className="px-6 pb-20 scroll-mt-24">
        <div className="max-w-3xl mx-auto">
          <h2 className="flex items-center gap-3 text-2xl md:text-3xl font-bold">
            <span className="w-10 h-10 rounded-xl bg-linear-to-br from-primary-500 to-accent-500 flex items-center justify-center shrink-0">
              <Milestone className="w-5 h-5 text-white" />
            </span>
            {t.futureTitle}
          </h2>
          <p className="mt-4 text-sm text-gray-400 leading-relaxed">{t.futureIntro}</p>
          <ul className="mt-8 space-y-4">
            {t.future.map((item, i) => (
              <motion.li
                key={i}
                initial={{ opacity: 0, x: -16 }}
                whileInView={{ opacity: 1, x: 0 }}
                transition={{ delay: i * 0.06 }}
                viewport={{ once: true }}
                className="flex gap-4 items-start glass rounded-xl border border-white/10 p-4"
              >
                <span className="mt-0.5 w-7 h-7 rounded-full bg-primary-500/15 border border-primary-500/40 text-primary-300 text-xs font-bold flex items-center justify-center shrink-0">
                  {i + 1}
                </span>
                <p className="text-sm text-gray-300 leading-relaxed">{item}</p>
              </motion.li>
            ))}
          </ul>
        </div>
      </section>

      {/* Privacidad — las mismas reglas en ambas direcciones */}
      <section className="px-6 pb-20">
        <div className="max-w-3xl mx-auto glass rounded-2xl border border-primary-500/30 bg-primary-500/5 p-6 flex gap-4">
          <ShieldCheck className="w-6 h-6 text-primary-400 shrink-0 mt-0.5" />
          <div>
            <h2 className="font-semibold text-primary-200 flex items-center gap-2">
              {t.privacyTitle}
              <KeyRound className="w-4 h-4 text-primary-400" />
            </h2>
            <p className="mt-2 text-sm text-gray-300 leading-relaxed">{t.privacy}</p>
          </div>
        </div>
      </section>

      <ClosingCta
        title={t.ctaTitle}
        description={t.ctaDescription}
        primaryLabel={t.ctaPrimary}
        secondaryLabel={t.ctaSecondary}
      />

      <Footer />
    </div>
  )
}

export default CasosDeUso
