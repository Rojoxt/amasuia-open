import { motion } from 'framer-motion'
import { useInView } from 'react-intersection-observer'
import { Camera, Map, AlertTriangle, Zap, Eye, Shield } from 'lucide-react'

import { useTranslations } from '../lib/translations'
import CardArt from './art'

const iconComponents = {
  Camera,
  Map,
  AlertTriangle,
  Zap,
  Eye,
  Shield,
}

const Features = ({ language }) => {
  const [ref, inView] = useInView({
    triggerOnce: true,
    threshold: 0.1,
  })

  const t = useTranslations(language)
  const features = t.features.items.map((feature, index) => {
    const Icon = iconComponents[feature.icon] || Camera
    const gradients = [
      'from-red-500 to-orange-500',
      'from-orange-500 to-amber-500',
      'from-red-600 to-red-400',
      'from-amber-500 to-yellow-500',
      'from-orange-600 to-red-600',
      'from-red-500 to-pink-500',
    ]

    return {
      ...feature,
      Icon,
      gradient: gradients[index % gradients.length],
    }
  })

  return (
    <section id="features" className="py-32 relative overflow-hidden">
      <div className="absolute inset-0 bg-linear-to-b from-transparent via-primary-500/5 to-transparent" />
      
      <div className="container mx-auto px-6 relative z-10">
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          animate={inView ? { opacity: 1, y: 0 } : {}}
          transition={{ duration: 0.8 }}
          className="text-center mb-20"
          ref={ref}
        >
          <h2 className="text-4xl md:text-6xl font-bold mb-6">
            {t.features.heading}
            <span className="gradient-text block mt-2">{t.features.highlight}</span>
          </h2>
          <p className="text-xl text-gray-400 max-w-3xl mx-auto">
            {t.features.description}
          </p>
        </motion.div>


        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-8">
          {features.map((feature, index) => (
            <motion.div
              key={index}
              initial={{ opacity: 0, y: 50 }}
              animate={inView ? { opacity: 1, y: 0 } : {}}
              transition={{ duration: 0.6, delay: index * 0.1 }}
              whileHover={{ y: -10 }}
              className="group relative"
            >
              <div className="glass rounded-2xl p-8 h-full border border-white/10 hover:border-primary-500/50 transition-all scan-line">
                <div className="h-36 mb-6 -mx-2 rounded-xl overflow-hidden border border-white/5 group-hover:border-primary-500/30 transition-colors">
                  <CardArt icon={feature.icon} />
                </div>
                <h3 className="text-2xl font-bold mb-4 text-white">{feature.title}</h3>
                <p className="text-gray-400 leading-relaxed">{feature.description}</p>
              </div>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  )
}

export default Features
