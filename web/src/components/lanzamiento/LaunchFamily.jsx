import { motion } from 'framer-motion'
import { Camera, FileText, Sparkles } from 'lucide-react'
import { Section, SectionTitle, Fade } from './shared'
import { stagger, item } from './anim'
import { useTranslations } from '../../lib/translations'

const icons = { Camera, FileText, Sparkles }
const badgeStyles = {
  now: 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300',
  next: 'bg-amber-500/15 border-amber-500/40 text-amber-300',
  horizon: 'bg-white/10 border-white/20 text-gray-300',
}

// La familia AmasuIA: cámaras hoy → PolicIA siguiente → horizonte.
const LaunchFamily = ({ language }) => {
  const t = useTranslations(language).lanzamiento.family

  return (
    <Section id="familia" className="bg-surface/40">
      <SectionTitle title={t.title} highlight={t.highlight} description={t.description} />

      <motion.div
        variants={stagger}
        initial="hidden"
        whileInView="visible"
        viewport={{ once: true, margin: '-80px' }}
        className="grid md:grid-cols-3 gap-6 max-w-5xl mx-auto"
      >
        {t.projects.map((p) => {
          const Icon = icons[p.icon] || Sparkles
          return (
            <motion.div key={p.name} variants={item} className="glass rounded-3xl p-8 border border-white/10 flex flex-col">
              <div className="flex items-center justify-between mb-6">
                <div className="w-12 h-12 rounded-2xl bg-linear-to-br from-primary-500 to-accent-500 flex items-center justify-center">
                  <Icon className="w-6 h-6 text-white" />
                </div>
                <span className={`text-[11px] font-semibold px-3 py-1 rounded-full border ${badgeStyles[p.state]}`}>
                  {p.badge}
                </span>
              </div>
              <h3 className="text-xl font-bold mb-3">{p.name}</h3>
              <p className="text-sm text-gray-400 leading-relaxed flex-1">{p.text}</p>
            </motion.div>
          )
        })}
      </motion.div>

      <Fade className="text-center text-lg text-gray-300 mt-12 max-w-3xl mx-auto">
        {t.punchline}
      </Fade>
    </Section>
  )
}

export default LaunchFamily
