import { useRef } from 'react'
import { motion, useScroll, useTransform } from 'framer-motion'
import { Camera, Cpu, PenLine, Layers, FileText } from 'lucide-react'
import { Section, SectionTitle } from './shared'
import { useTranslations } from '../../lib/translations'

const icons = { Camera, Cpu, PenLine, Layers, FileText }

// Cómo funciona: línea de progreso scroll-driven a lo largo de los 5 pasos.
const LaunchPipeline = ({ language }) => {
  const t = useTranslations(language).lanzamiento.pipeline
  const ref = useRef(null)
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start 0.75', 'end 0.6'] })
  const lineScale = useTransform(scrollYProgress, [0, 1], [0, 1])

  return (
    <Section id="como-funciona" className="bg-surface/40">
      <SectionTitle title={t.title} highlight={t.highlight} />

      <div ref={ref} className="relative max-w-3xl mx-auto">
        {/* Línea de progreso vertical */}
        <div className="absolute left-7 top-2 bottom-2 w-px bg-white/10" aria-hidden="true" />
        <motion.div
          style={{ scaleY: lineScale, transformOrigin: 'top' }}
          className="absolute left-7 top-2 bottom-2 w-px bg-linear-to-b from-primary-500 to-accent-500"
          aria-hidden="true"
        />

        <div className="space-y-10">
          {t.steps.map((s, i) => {
            const Icon = icons[s.icon] || Camera
            return (
              <motion.div
                key={s.title}
                initial={{ opacity: 0, x: -30 }}
                whileInView={{ opacity: 1, x: 0 }}
                viewport={{ once: true, margin: '-60px' }}
                transition={{ duration: 0.6, delay: i * 0.05 }}
                className="flex gap-6 items-start"
              >
                <div className="w-14 h-14 shrink-0 rounded-2xl glass border border-primary-500/40 flex items-center justify-center relative z-10 bg-canvas">
                  <Icon className="w-6 h-6 text-primary-400" />
                </div>
                <div className="pt-1">
                  <h3 className="text-xl font-bold mb-1">{s.title}</h3>
                  <p className="text-gray-400 leading-relaxed">{s.text}</p>
                </div>
              </motion.div>
            )
          })}
        </div>
      </div>
    </Section>
  )
}

export default LaunchPipeline
