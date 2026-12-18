import { motion, useReducedMotion } from 'framer-motion'
import { ChevronDown } from 'lucide-react'
import { useTranslations } from '../../lib/translations'
import LaunchNeighborhoodScene from './LaunchNeighborhoodScene'

// Signature: las tres máximas quechua aparecen; llulla/quella se atenúan,
// "ama sua" queda solo y se fusiona con "+ IA" → AMASuIA.
const LaunchHero = ({ language }) => {
  const t = useTranslations(language).lanzamiento.hero
  const reduce = useReducedMotion()

  return (
    <section className="relative min-h-dvh pt-24 pb-12 flex items-center justify-center overflow-hidden">
      {/* Fondo: grid tenue + blobs — decorativo, no LCP */}
      <div className="absolute inset-0" aria-hidden="true">
        <div className="absolute top-1/4 -left-1/4 w-96 h-96 bg-primary-500/15 rounded-full blur-3xl" />
        <div className="absolute bottom-1/4 -right-1/4 w-96 h-96 bg-accent-500/15 rounded-full blur-3xl" />
        <div className="absolute inset-0 opacity-[0.07]" style={{
          backgroundImage: 'linear-gradient(rgba(239,68,68,.5) 1px, transparent 1px), linear-gradient(90deg, rgba(239,68,68,.5) 1px, transparent 1px)',
          backgroundSize: '56px 56px',
        }} />
      </div>

      <div className="container mx-auto px-6 text-center relative z-10">
        {/* Las tres máximas — secuencia determinista */}
        <div className="flex flex-wrap items-baseline justify-center gap-x-6 gap-y-2 text-2xl md:text-4xl font-bold mb-10" lang="qu">
          <motion.span
            initial={reduce ? false : { opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.4, duration: 0.6 }}
            className="text-white"
          >
            {t.maxims[0]}
          </motion.span>
          <motion.span
            initial={reduce ? false : { opacity: 0, y: 20 }}
            animate={{ opacity: 0.25, y: 0 }}
            transition={{ opacity: { delay: 2.2, duration: 1.2 }, y: { delay: 0.7, duration: 0.6 } }}
            className="text-gray-300"
          >
            {t.maxims[1]}
          </motion.span>
          <motion.span
            initial={reduce ? false : { opacity: 0, y: 20 }}
            animate={{ opacity: 0.25, y: 0 }}
            transition={{ opacity: { delay: 2.2, duration: 1.2 }, y: { delay: 1.0, duration: 0.6 } }}
            className="text-gray-300"
          >
            {t.maxims[2]}
          </motion.span>
        </div>

        <motion.p
          initial={reduce ? false : { opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 1.4, duration: 0.8 }}
          className="text-gray-400 text-lg md:text-xl mb-6"
        >
          {t.maximsSub}
        </motion.p>

        {/* La fusión */}
        <motion.h1
          initial={reduce ? false : { opacity: 0, scale: 0.92 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ delay: 2.6, duration: 1, ease: [0.22, 1, 0.36, 1] }}
          className="text-5xl sm:text-6xl md:text-8xl font-bold tracking-tight"
        >
          <span className="text-white">ama sua</span>
          <motion.span
            initial={reduce ? false : { opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 3.4, duration: 0.8 }}
            className="gradient-text"
          >
            {' '}+ IA
          </motion.span>
        </motion.h1>

        <motion.p
          initial={reduce ? false : { opacity: 0, y: 24 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 4.2, duration: 0.8 }}
          className="text-xl md:text-2xl text-gray-400 max-w-3xl mx-auto mt-8 leading-relaxed"
        >
          {t.subtitle}
        </motion.p>

        <motion.div
          initial={reduce ? false : { opacity: 0, y: 30 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 4.8, duration: 1 }}
          className="mt-10"
        >
          <LaunchNeighborhoodScene />
        </motion.div>

        <motion.div
          initial={reduce ? false : { opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 5.4, duration: 0.8 }}
          className="mt-10"
        >
          <motion.div
            animate={reduce ? {} : { y: [0, 10, 0] }}
            transition={{ duration: 2, repeat: Infinity }}
            className="inline-flex flex-col items-center text-gray-500"
          >
            <span className="text-sm mb-2">{t.scroll}</span>
            <ChevronDown className="w-5 h-5" />
          </motion.div>
        </motion.div>
      </div>
    </section>
  )
}

export default LaunchHero
