import { motion } from 'framer-motion'
import { XCircle } from 'lucide-react'
import { Section, SectionTitle, Fade } from './shared'
import { stagger, item } from './anim'
import { useTranslations } from '../../lib/translations'

// "Lo que AmasuIA NO hace" — la sección que genera más confianza.
const LaunchLimits = ({ language }) => {
  const t = useTranslations(language).lanzamiento.limits

  return (
    <Section id="limites">
      <SectionTitle title={t.title} highlight={t.highlight} description={t.description} />

      <motion.div
        variants={stagger}
        initial="hidden"
        whileInView="visible"
        viewport={{ once: true, margin: '-80px' }}
        className="max-w-3xl mx-auto space-y-4"
      >
        {t.items.map((l) => (
          <motion.div key={l.title} variants={item} className="glass rounded-2xl p-5 border border-white/10 flex gap-4 items-start">
            <XCircle className="w-5 h-5 text-red-400/80 shrink-0 mt-0.5" />
            <div>
              <div className="font-semibold text-white mb-1">{l.title}</div>
              <p className="text-sm text-gray-400 leading-relaxed">{l.text}</p>
            </div>
          </motion.div>
        ))}
      </motion.div>

      <Fade className="text-center text-lg text-gray-300 mt-12 max-w-2xl mx-auto italic">
        {t.punchline}
      </Fade>
    </Section>
  )
}

export default LaunchLimits
