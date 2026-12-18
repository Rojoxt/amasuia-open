import { motion } from 'framer-motion'
import { Network, Cpu, FileCheck } from 'lucide-react'
import { Section, SectionTitle, Fade } from './shared'
import { stagger, item } from './anim'
import { useTranslations } from '../../lib/translations'

const icons = { Network, Cpu, FileCheck }

// Los tres pilares de AmasuIA.
const LaunchPillars = ({ language }) => {
  const t = useTranslations(language).lanzamiento.pillars

  return (
    <Section id="que-es">
      <SectionTitle title={t.title} description={t.description} />

      <motion.div
        variants={stagger}
        initial="hidden"
        whileInView="visible"
        viewport={{ once: true, margin: '-80px' }}
        className="grid md:grid-cols-3 gap-6 max-w-6xl mx-auto"
      >
        {t.items.map((p, i) => {
          const Icon = icons[p.icon] || Network
          return (
            <motion.div key={p.title} variants={item} className="glass rounded-3xl p-8 border border-white/10 hover:border-primary-500/40 transition-colors">
              <div className="w-14 h-14 rounded-2xl bg-linear-to-br from-primary-500 to-accent-500 flex items-center justify-center mb-6">
                <Icon className="w-7 h-7 text-white" />
              </div>
              <div className="text-xs font-mono text-primary-400 mb-2">0{i + 1}</div>
              <h3 className="text-2xl font-bold mb-3">{p.title}</h3>
              <p className="text-gray-400 leading-relaxed">{p.text}</p>
            </motion.div>
          )
        })}
      </motion.div>

      <Fade delay={0.4} className="text-center text-xl text-gray-300 mt-14 font-medium max-w-3xl mx-auto">
        {t.punchline}
      </Fade>
    </Section>
  )
}

export default LaunchPillars
