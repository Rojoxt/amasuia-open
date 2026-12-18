import { motion } from 'framer-motion'
import { useInView } from 'react-intersection-observer'
import { Github, ArrowRight } from 'lucide-react'
import useStore from '../store/useStore'
import { useTranslations } from '../lib/translations'

// Sección "Código abierto" de la landing: desde el lanzamiento el
// botón navega a la org de GitHub — los repos se liberan progresivamente.
const OpenSource = () => {
  const { language } = useStore()
  const t = useTranslations(language)
  const copy = t.openSource

  const [ref, inView] = useInView({
    triggerOnce: true,
    threshold: 0.2,
  })

  return (
    <section className="py-32 relative overflow-hidden">
      <div className="absolute inset-0">
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[700px] h-[700px] bg-linear-to-r from-primary-500/15 to-accent-500/15 rounded-full blur-3xl" />
      </div>

      <div className="container mx-auto px-6 relative z-10" ref={ref}>
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          animate={inView ? { opacity: 1, y: 0 } : {}}
          className="text-center max-w-3xl mx-auto"
        >
          <span className="inline-flex items-center gap-2 px-4 py-1 rounded-full bg-white/5 border border-white/10 text-sm uppercase tracking-wide text-gray-300">
            <Github className="w-4 h-4 text-primary-400" />
            {copy.badge}
          </span>
          <h2 className="mt-6 text-4xl md:text-6xl font-bold leading-tight">
            {copy.title}
            <span className="gradient-text block mt-2">{copy.highlight}</span>
          </h2>
          <p className="mt-6 text-xl text-gray-400 leading-relaxed">
            {copy.description}
          </p>

          <motion.a
            href="https://github.com/despacho-platform"
            target="_blank"
            rel="noopener noreferrer"
            whileHover={{ scale: 1.05 }}
            whileTap={{ scale: 0.95 }}
            className="group mt-10 inline-flex items-center justify-center gap-3 px-10 py-5 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-white text-lg font-semibold hover:shadow-lg hover:shadow-primary-500/50 transition-all"
          >
            <Github className="w-6 h-6" />
            {copy.cta}
            <ArrowRight className="w-5 h-5 group-hover:translate-x-1 transition-transform" />
          </motion.a>
          <p className="mt-4 text-sm text-gray-500">{copy.note}</p>
        </motion.div>
      </div>

    </section>
  )
}

export default OpenSource
