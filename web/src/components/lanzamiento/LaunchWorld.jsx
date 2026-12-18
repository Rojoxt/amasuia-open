import { motion } from 'framer-motion'
import { ShieldAlert, Camera, FileWarning, TrendingUp } from 'lucide-react'
import { Section, SectionTitle, Counter } from './shared'
import { stagger, item } from './anim'
import { useTranslations } from '../../lib/translations'

const icons = { ShieldAlert, Camera, FileWarning, TrendingUp }

// Antecedentes: el mundo ya lo intentó — dos errores documentados, y el
// dato de Detroit que lo cambia todo (counter 19→38).
const LaunchWorld = ({ language }) => {
  const t = useTranslations(language).lanzamiento.world

  return (
    <Section id="mundo">
      <SectionTitle title={t.title} highlight={t.highlight} description={t.description} />

      <div className="grid lg:grid-cols-2 gap-10 max-w-6xl mx-auto items-start">
        {/* Timeline de antecedentes */}
        <motion.div
          variants={stagger}
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true, margin: '-60px' }}
          className="space-y-4"
        >
          {t.items.map((it) => {
            const Icon = icons[it.icon] || ShieldAlert
            return (
              <motion.div key={it.name} variants={item} className="glass rounded-2xl p-5 border border-white/10 flex gap-4">
                <div className="w-11 h-11 shrink-0 rounded-xl bg-red-500/15 border border-red-500/20 flex items-center justify-center">
                  <Icon className="w-5 h-5 text-red-400" />
                </div>
                <div>
                  <div className="flex items-baseline gap-2 flex-wrap">
                    <span className="font-bold text-white">{it.name}</span>
                    <span className="text-xs text-gray-500 font-mono">{it.place}</span>
                  </div>
                  <p className="text-sm text-gray-400 mt-1 leading-relaxed">{it.text}</p>
                </div>
              </motion.div>
            )
          })}
        </motion.div>

        {/* El dato Detroit */}
        <motion.div
          initial={{ opacity: 0, scale: 0.92 }}
          whileInView={{ opacity: 1, scale: 1 }}
          viewport={{ once: true, margin: '-60px' }}
          transition={{ duration: 0.8, ease: [0.22, 1, 0.36, 1] }}
          className="glass rounded-3xl p-10 border border-primary-500/30 text-center lg:sticky lg:top-28"
        >
          <p className="text-sm uppercase tracking-widest text-gray-500 mb-6">{t.detroit.caption}</p>
          <div className="flex items-end justify-center gap-4 mb-6">
            <span className="text-4xl font-bold text-gray-500">
              <Counter from={0} to={19} format={(v) => `${Math.round(v)}%`} />
            </span>
            <span className="text-2xl text-gray-600 pb-1">→</span>
            <span className="text-7xl font-bold gradient-text">
              <Counter from={0} to={38} duration={2.4} format={(v) => `${Math.round(v)}%`} />
            </span>
          </div>
          <p className="text-lg text-gray-300 leading-relaxed mb-4">{t.detroit.text}</p>
          <p className="text-xs text-gray-500 font-mono">{t.detroit.source}</p>
          <div className="mt-8 pt-6 border-t border-white/10">
            <p className="text-xl font-semibold text-white">{t.detroit.punchline}</p>
          </div>
        </motion.div>
      </div>
    </Section>
  )
}

export default LaunchWorld
