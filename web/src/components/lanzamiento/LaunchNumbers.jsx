import { motion } from 'framer-motion'
import { Section, SectionTitle, Counter } from './shared'
import { stagger, item } from './anim'
import { useTranslations } from '../../lib/translations'

const FMT = {
  int: (v) => Math.round(v).toLocaleString('es-PE'),
  money: (v) => `S/${v.toFixed(1)}`,
  pct: (v) => `${Math.round(v)}%`,
}

// Los números medidos — nada prometido, todo verificado.
const LaunchNumbers = ({ language }) => {
  const t = useTranslations(language).lanzamiento.numbers

  return (
    <Section id="numeros">
      <SectionTitle title={t.title} highlight={t.highlight} description={t.description} />

      <motion.div
        variants={stagger}
        initial="hidden"
        whileInView="visible"
        viewport={{ once: true, margin: '-80px' }}
        className="grid grid-cols-2 lg:grid-cols-4 gap-4 max-w-5xl mx-auto"
      >
        {t.stats.map((s) => (
          <motion.div key={s.label} variants={item} className="glass rounded-3xl p-8 border border-white/10 text-center">
            <div className="text-4xl md:text-5xl font-bold gradient-text mb-3">
              {s.valueText
                ? s.valueText
                : <Counter to={s.value} duration={2.2} format={FMT[s.fmt] || FMT.int} />}
            </div>
            <div className="text-sm font-semibold text-white mb-1">{s.label}</div>
            <div className="text-xs text-gray-500 leading-relaxed">{s.sub}</div>
          </motion.div>
        ))}
      </motion.div>

      <motion.div
        initial={{ opacity: 0, y: 20 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true }}
        className="max-w-3xl mx-auto mt-10 glass rounded-2xl p-6 border border-primary-500/30 text-center"
      >
        <p className="text-gray-300 leading-relaxed">{t.municipal}</p>
      </motion.div>
    </Section>
  )
}

export default LaunchNumbers
