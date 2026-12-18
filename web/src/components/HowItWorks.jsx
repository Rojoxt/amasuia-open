import { useRef, useEffect, useState } from 'react'
import { motion, useScroll, useTransform } from 'framer-motion'
import { Camera, Brain, Bell, Shield, Map, CheckCircle } from 'lucide-react'

import { useTranslations } from '../lib/translations'
import CardArt from './art'

const iconMap = {
  Camera,
  Brain,
  Bell,
  Shield,
  Map,
  CheckCircle,
}

const HowItWorks = ({ language }) => {
  const containerRef = useRef(null)
  const contentRef = useRef(null)
  const [containerWidth, setContainerWidth] = useState(0)

  const { scrollYProgress } = useScroll({
    target: containerRef,
    offset: ["start start", "end end"]
  })

  const x = useTransform(scrollYProgress, (value) => -value * containerWidth)

  const gradients = [
    'from-red-500 to-orange-500',
    'from-orange-500 to-amber-500',
    'from-amber-500 to-yellow-500',
    'from-red-600 to-red-400',
    'from-orange-600 to-red-600',
    'from-red-500 to-pink-500',
  ]

  const t = useTranslations(language)

  const steps = t.howItWorks.steps.map((step, index) => ({
    ...step,
    icon: iconMap[step.icon] || Camera,
    color: gradients[index % gradients.length],
  }))

  useEffect(() => {
    const updateWidth = () => {
      if (!containerRef.current || !contentRef.current) return
      const availableWidth = contentRef.current.scrollWidth - containerRef.current.offsetWidth
      setContainerWidth(Math.max(availableWidth, 0))
    }

    updateWidth()
    window.addEventListener('resize', updateWidth)

    return () => window.removeEventListener('resize', updateWidth)
  }, [language, steps.length])

  return (
    <div id="how-it-works" ref={containerRef} className="story relative" style={{ height: '300vh' }}>
      <div className="sticky top-0 h-dvh flex flex-col overflow-hidden bg-linear-to-b from-transparent to-primary-500/5">
        <div className="container mx-auto px-6 pt-24 pb-12 relative z-20">
          <motion.h2
            initial={{ opacity: 0, y: 30 }}
            whileInView={{ opacity: 1, y: 0 }}
            className="text-4xl md:text-6xl font-bold text-center mb-4"
          >
            {t.howItWorks.heading}
            <span className="gradient-text block mt-2">{t.howItWorks.highlight}</span>
          </motion.h2>
        </div>

        <motion.div
          ref={contentRef}
          style={{ x }}
          className="story-track flex gap-8 px-6 pb-16 relative z-10"
        >
          {steps.map((step, index) => (
            <motion.div
              key={index}
              className="shrink-0 w-[85vw] max-w-[500px]"
              initial={{ opacity: 0, scale: 0.8 }}
              whileInView={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.5 }}
            >
              <div className="glass rounded-3xl p-5 sm:p-8 h-full border border-white/10 hover:border-primary-500/50 transition-all">
                <div className="relative mb-6">
                  <div className="h-40 rounded-2xl overflow-hidden border border-white/5">
                    <CardArt icon={t.howItWorks.steps[index].icon} />
                  </div>
                  <div className="absolute top-3 right-4 text-5xl font-bold text-white/15">{t.howItWorks.steps[index].step}</div>
                </div>
                <h3 className="text-3xl font-bold mb-4 text-white">{t.howItWorks.steps[index].title}</h3>
                <p className="text-gray-400 mb-6 text-lg leading-relaxed">{t.howItWorks.steps[index].description}</p>
                <div className="space-y-3">
                  {t.howItWorks.steps[index].details.map((detail, idx) => (
                    <div key={idx} className="flex items-center space-x-2">
                      <div className={`w-2 h-2 rounded-full bg-linear-to-r ${step.color}`} />
                      <span className="text-gray-300">{detail}</span>
                    </div>
                  ))}
                </div>
              </div>
            </motion.div>
          ))}
        </motion.div>
      </div>
    </div>
  )
}

export default HowItWorks
