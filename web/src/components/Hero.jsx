import { useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import { ArrowRight, Shield, Eye, Camera, AlertTriangle } from 'lucide-react'

import { useTranslations } from '../lib/translations'
import HeroScene from './HeroScene'

const Hero = ({ language }) => {
  const t = useTranslations(language)
  const navigate = useNavigate()

  const floatingAnimation = {
    y: [0, -20, 0],
    transition: {
      duration: 6,
      repeat: Infinity,
      ease: "easeInOut"
    }
  }

  return (
    <section className="relative min-h-svh flex items-center justify-center overflow-hidden pt-[calc(var(--public-nav-height)+2rem)] pb-10">
      {/* Animated background - Security theme */}
      <div className="absolute inset-0 overflow-hidden">
        <div className="absolute top-1/4 -left-1/4 w-96 h-96 bg-primary-500/20 rounded-full blur-3xl animate-pulse-alert" />
        <div className="absolute bottom-1/4 -right-1/4 w-96 h-96 bg-accent-500/20 rounded-full blur-3xl animate-pulse-alert" style={{ animationDelay: '2s' }} />
        
        {/* Grid pattern */}
        <div className="absolute inset-0 opacity-10">
          <div className="w-full h-full" style={{
            backgroundImage: 'linear-gradient(rgba(239, 68, 68, 0.1) 1px, transparent 1px), linear-gradient(90deg, rgba(239, 68, 68, 0.1) 1px, transparent 1px)',
            backgroundSize: '50px 50px',
          }} />
        </div>
      </div>

      <div className="container mx-auto px-6 relative z-10">
        <div className="grid lg:grid-cols-2 gap-12 items-center">
          {/* Left Column - Content */}
          <div className="space-y-3 min-[375px]:space-y-5">
            <motion.div
              initial={{ opacity: 0, y: 30 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.8 }}
              className="inline-flex items-center space-x-2 px-4 py-2 rounded-full glass border border-primary-500/30"
            >
              <AlertTriangle className="w-4 h-4 shrink-0 text-primary-400 animate-pulse" />
              <span className="text-xs min-[375px]:text-sm text-gray-300">{t.hero.badge}</span>
            </motion.div>

            <motion.h1
              initial={{ opacity: 0, y: 30 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.8, delay: 0.2 }}
              className="text-[clamp(2.125rem,9.75vw,2.75rem)] sm:text-5xl lg:text-[clamp(2.75rem,3.95vw,3.875rem)] font-bold tracking-tight leading-[1.12]"
            >
              {t.hero.title[0]}
              <span className="gradient-text block mt-1">
                {t.hero.title[1]}
              </span>
              {t.hero.title[2]}
            </motion.h1>

            <motion.p
              initial={{ opacity: 0, y: 30 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.8, delay: 0.4 }}
              className="text-sm min-[375px]:text-base xl:text-lg text-gray-400 max-w-2xl"
            >
              {t.hero.description}
            </motion.p>

            <motion.div
              initial={{ opacity: 0, y: 30 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.8, delay: 0.6 }}
              className="flex flex-col sm:flex-row sm:flex-wrap gap-3"
            >
              <motion.button
                whileHover={{ scale: 1.05 }}
                whileTap={{ scale: 0.95 }}
                onClick={() => navigate('/lanzamiento')}
                className="group px-5 py-3 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-white font-semibold flex items-center justify-center space-x-2 hover:shadow-lg hover:shadow-primary-500/50 transition-all"
              >
                <span>{t.hero.primaryCta}</span>
                <ArrowRight className="w-5 h-5 group-hover:translate-x-1 transition-transform" />
              </motion.button>
              <motion.button
                whileHover={{ scale: 1.05 }}
                whileTap={{ scale: 0.95 }}
                onClick={() => navigate('/conectar-camara')}
                className="px-5 py-3 rounded-full glass border border-white/10 text-white font-semibold hover:bg-white/5 transition-all"
              >
                {t.hero.secondaryCta}
              </motion.button>
            </motion.div>

            {/* Stats */}
            <motion.div
              initial={{ opacity: 0, y: 30 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.8, delay: 0.8 }}
              className="grid grid-cols-3 gap-3 sm:gap-5 pt-2"
            >
              {t.hero.stats.map((stat, index) => {
                const iconMap = [Camera, Eye, Shield]
                const StatIcon = iconMap[index] || Camera

                return (
                  <div key={`${stat.label}-${index}`} className="text-center">
                    <StatIcon className="w-6 h-6 text-primary-400 mx-auto mb-2" />
                    <div className="text-xl font-bold text-white">{stat.value}</div>
                    <div className="text-xs sm:text-sm text-gray-400">{stat.label}</div>
                  </div>
                )
              })}
            </motion.div>
          </div>

          {/* Right Column - la promesa animada: el barrio vigilado mientras chambeas */}
          <motion.div
            animate={floatingAnimation}
            className="relative mt-6 lg:mt-0 max-w-md mx-auto w-full lg:max-w-none"
          >
            <HeroScene language={language} />
          </motion.div>
        </div>
      </div>
    </section>
  )
}

export default Hero
