import { motion } from 'framer-motion'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, GitBranch, Camera } from 'lucide-react'
import { Section } from './shared'
import { stagger, item } from './anim'
import { useTranslations } from '../../lib/translations'

// Cierre: "el ama sua no es una palabra antigua — es una promesa que por
// fin tiene herramientas" + call to action.
const LaunchClose = ({ language }) => {
  const t = useTranslations(language).lanzamiento.close
  const navigate = useNavigate()

  return (
    <Section id="cierre" className="min-h-[80vh] flex items-center">
      <motion.div
        variants={stagger}
        initial="hidden"
        whileInView="visible"
        viewport={{ once: true, margin: '-100px' }}
        className="text-center max-w-4xl mx-auto w-full"
      >
        <motion.p variants={item} className="text-2xl md:text-3xl text-gray-400 mb-6" lang="qu">
          ama sua
        </motion.p>
        <motion.h2 variants={item} className="text-4xl md:text-6xl font-bold leading-tight mb-10">
          {t.title}
          <span className="gradient-text block mt-3">{t.highlight}</span>
        </motion.h2>
        <motion.p variants={item} className="text-xl text-gray-400 leading-relaxed mb-12 max-w-2xl mx-auto">
          {t.text}
        </motion.p>

        <motion.div variants={item} className="flex flex-col sm:flex-row gap-4 justify-center">
          <motion.button
            whileHover={{ scale: 1.05 }}
            whileTap={{ scale: 0.95 }}
            onClick={() => navigate('/conectar-camara')}
            className="group px-8 py-4 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-white font-semibold flex items-center justify-center gap-2 hover:shadow-lg hover:shadow-primary-500/50 transition-all"
          >
            <Camera className="w-5 h-5" />
            {t.ctaPrimary}
            <ArrowRight className="w-5 h-5 group-hover:translate-x-1 transition-transform" />
          </motion.button>
          <motion.button
            whileHover={{ scale: 1.05 }}
            whileTap={{ scale: 0.95 }}
            onClick={() => navigate('/compatibilidad')}
            className="px-8 py-4 rounded-full glass border border-white/10 text-white font-semibold hover:bg-white/5 transition-all flex items-center justify-center gap-2"
          >
            <GitBranch className="w-5 h-5" />
            {t.ctaSecondary}
          </motion.button>
        </motion.div>

        <motion.p variants={item} className="text-sm text-gray-500 mt-14">
          {t.footnote}
        </motion.p>
      </motion.div>
    </Section>
  )
}

export default LaunchClose
