import { Link } from 'react-router-dom'
import { motion } from 'framer-motion'
import { ArrowRight, Download, CalendarCheck } from 'lucide-react'

// CTA de cierre para páginas de contenido (cronograma, casos de uso):
// el funnel real del piloto — registro al evento del 18 dic — en vez
// de dejar al usuario en un dead-end al final de la página.
const ClosingCta = ({ title, description, primaryLabel, secondaryLabel }) => {

  return (
    <section className="px-6 pb-24">
      <motion.div
        initial={{ opacity: 0, y: 24 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true }}
        className="max-w-3xl mx-auto text-center glass rounded-3xl border border-primary-500/30 bg-linear-to-br from-primary-500/10 to-accent-500/5 p-10"
      >
        <span className="inline-flex items-center gap-2 px-4 py-1 rounded-full bg-white/5 border border-white/10 text-xs uppercase tracking-wide text-gray-300">
          <CalendarCheck className="w-3.5 h-3.5 text-primary-400" />
          18 · 12 · 2026
        </span>
        <h2 className="mt-5 text-3xl md:text-4xl font-bold leading-tight">{title}</h2>
        <p className="mt-4 text-gray-300 leading-relaxed max-w-xl mx-auto">{description}</p>
        <div className="mt-8 flex flex-col sm:flex-row items-center justify-center gap-4">
          <motion.div whileHover={{ scale: 1.05 }} whileTap={{ scale: 0.95 }}>
            <Link
              to="/registro"
              className="group inline-flex items-center gap-2 px-8 py-4 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-white font-semibold hover:shadow-lg hover:shadow-primary-500/50 transition-all"
            >
              {primaryLabel}
              <ArrowRight className="w-5 h-5 group-hover:translate-x-1 transition-transform" />
            </Link>
          </motion.div>
          <Link
            to="/descargar"
            className="inline-flex items-center gap-2 px-8 py-4 rounded-full border border-white/30 text-white font-semibold hover:bg-white/10 transition-all"
          >
            <Download className="w-5 h-5" />
            {secondaryLabel}
          </Link>
        </div>
      </motion.div>
    </section>
  )
}

export default ClosingCta
