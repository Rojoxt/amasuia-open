import { useEffect, useRef, useState } from 'react'
import { motion, useScroll, useTransform } from 'framer-motion'
import { AlertTriangle, CheckCircle2, CircleDot, CalendarClock, Milestone } from 'lucide-react'
import Navbar from '../components/Navbar'
import Footer from '../components/Footer'
import ClosingCta from '../components/ClosingCta'
import useStore from '../store/useStore'
import { useTranslations, useLazyNamespace } from '../lib/translations'

// Copy de la página en chunk lazy — mismo patrón que /lanzamiento.
const loadCronograma = () => import('../lib/translations/cronograma')

const STATUS_STYLE = {
  done: 'text-green-300 bg-green-500/10 border-green-500/30',
  current: 'text-primary-300 bg-primary-500/10 border-primary-500/40',
  next: 'text-gray-300 bg-white/5 border-white/15',
}

const STATUS_ICON = {
  done: CheckCircle2,
  current: CircleDot,
  next: CalendarClock,
}

// Punto de la línea de tiempo: se enciende cuando el progreso del
// scroll llega a su tramo — sin estado, pura motion-value.
function TimelineDot({ progress, index, total, status }) {
  const start = total <= 1 ? 0 : index / (total - 1)
  const opacity = useTransform(progress, [Math.max(start - 0.08, 0), start], [0.25, 1])
  const scale = useTransform(progress, [Math.max(start - 0.08, 0), start], [0.7, 1])
  const color =
    status === 'done' ? 'bg-green-400' : status === 'current' ? 'bg-primary-400' : 'bg-gray-400'
  return (
    <motion.div
      style={{ opacity, scale }}
      className={`w-3.5 h-3.5 rounded-full ${color} ring-4 ring-canvas z-10`}
    />
  )
}

// /cronograma — scrollytelling horizontal: el tiempo fluye a la
// derecha mientras el usuario scrollea hacia abajo (misma mecánica
// sticky + useScroll que HowItWorks). El disclaimer queda estático
// arriba: es texto legal, no decoración narrativa.
const Cronograma = () => {
  const { language } = useStore()
  const ready = useLazyNamespace('cronograma', loadCronograma)
  const t = useTranslations(language).cronograma

  const containerRef = useRef(null)
  const trackRef = useRef(null)
  const [xRange, setXRange] = useState(0)

  const { scrollYProgress } = useScroll({
    target: containerRef,
    offset: ['start start', 'end end'],
  })
  const x = useTransform(scrollYProgress, (v) => -v * xRange)
  const progressScale = useTransform(scrollYProgress, [0, 1], [0, 1])

  const phaseCount = t?.phases?.length || 0

  useEffect(() => {
    const measure = () => {
      if (!containerRef.current || !trackRef.current) return
      const overflow = trackRef.current.scrollWidth - containerRef.current.offsetWidth
      setXRange(Math.max(overflow, 0))
    }
    measure()
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
  }, [ready, language, phaseCount])

  if (!ready || !t) return <div className="min-h-screen bg-canvas" />

  return (
    <div className="min-h-screen bg-linear-to-br from-canvas via-surface to-canvas text-white">
      <Navbar />

      <header className="pt-32 pb-12 px-6">
        <div className="max-w-3xl mx-auto text-center">
          <span className="inline-flex items-center gap-2 px-4 py-1 rounded-full bg-white/5 border border-white/10 text-sm uppercase tracking-wide text-gray-300">
            <Milestone className="w-4 h-4 text-primary-400" />
            {t.badge}
          </span>
          <h1 className="mt-6 text-4xl md:text-5xl font-bold leading-tight">{t.title}</h1>
          <p className="mt-4 text-lg text-gray-300">{t.description}</p>
        </div>
      </header>

      {/* Disclaimer — estático y visible, antes de cualquier fecha */}
      <section className="px-6 pb-8">
        <div className="max-w-3xl mx-auto glass rounded-2xl border border-amber-500/30 bg-amber-500/5 p-6 flex gap-4">
          <AlertTriangle className="w-6 h-6 text-amber-400 shrink-0 mt-0.5" />
          <div>
            <h2 className="font-semibold text-amber-200">{t.disclaimerTitle}</h2>
            <p className="mt-2 text-sm text-gray-300 leading-relaxed">{t.disclaimer}</p>
          </div>
        </div>
      </section>

      {/* Scrollytelling horizontal — el scroll vertical empuja la
          línea de tiempo hacia la izquierda */}
      <div ref={containerRef} className="story relative" style={{ height: `${140 + phaseCount * 60}vh` }}>
        <div className="sticky top-0 h-dvh pt-24 flex flex-col justify-center overflow-hidden">
          {/* Línea de tiempo con progreso — lectura de conjunto del
              estado: completada / en curso / tentativa */}
          <div className="px-6 mb-10">
            <div className="max-w-5xl mx-auto relative">
              <div className="absolute top-1/2 left-0 right-0 h-0.5 -translate-y-1/2 bg-white/10 rounded" />
              <motion.div
                style={{ scaleX: progressScale }}
                className="absolute top-1/2 left-0 right-0 h-0.5 -translate-y-1/2 bg-linear-to-r from-green-400 via-primary-400 to-gray-400 rounded origin-left"
              />
              <div className="relative flex justify-between">
                {t.phases.map((phase, i) => (
                  <TimelineDot
                    key={phase.title}
                    progress={scrollYProgress}
                    index={i}
                    total={t.phases.length}
                    status={phase.status}
                  />
                ))}
              </div>
            </div>
          </div>

          {/* Pista horizontal de fases — cards responsivas (el ancho
              fijo de 500px de HowItWorks se cortaba en móvil) */}
          <motion.div ref={trackRef} style={{ x }} className="story-track flex gap-6 px-6 items-stretch">
            {t.phases.map((phase) => {
              const Icon = STATUS_ICON[phase.status] || CalendarClock
              return (
                <article
                  key={phase.title}
                  className={`shrink-0 w-[85vw] max-w-[480px] glass rounded-3xl border p-5 sm:p-8 flex flex-col ${
                    phase.status === 'current' ? 'border-primary-500/40' : 'border-white/10'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <span
                      className={`inline-flex items-center gap-1.5 text-xs font-medium px-3 py-1 rounded-full border ${STATUS_STYLE[phase.status]}`}
                    >
                      <Icon className="w-3.5 h-3.5" />
                      {t.status[phase.status]}
                    </span>
                    <span className="text-sm text-gray-400 font-medium">{phase.dates}</span>
                  </div>
                  <h2 className="mt-4 text-2xl font-semibold">{phase.title}</h2>
                  <p className="mt-2 text-gray-300 text-sm leading-relaxed">{phase.description}</p>
                  <ul className="mt-4 space-y-2">
                    {phase.bullets.map((b) => (
                      <li key={b} className="flex items-start gap-2 text-sm text-gray-200">
                        <span className="w-1.5 h-1.5 rounded-full bg-primary-400 mt-1.5 shrink-0" />
                        {b}
                      </li>
                    ))}
                  </ul>
                </article>
              )
            })}
          </motion.div>
        </div>
      </div>

      <section className="px-6 pb-10 pt-4">
        <p className="text-center text-sm text-gray-500 max-w-2xl mx-auto">{t.closing}</p>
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

export default Cronograma
