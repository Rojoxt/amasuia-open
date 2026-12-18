import { motion } from 'framer-motion'
import { useInView } from 'react-intersection-observer'
import { Shield, Lock, Eye, Users, MapPin, Activity } from 'lucide-react'
import { useTranslations } from '../lib/translations'
import CardArt from './art'
import useStore from '../store/useStore'

const SecurityFeatures = () => {
  const { language } = useStore()
  const t = useTranslations(language)
  const security = t.security

  const [ref, inView] = useInView({
    triggerOnce: true,
    threshold: 0.1,
  })

  const iconMap = {
    Shield,
    Lock,
    Eye,
    Users,
    MapPin,
    Activity,
  }

  const features = security.items.map((item) => ({
    ...item,
    icon: iconMap[item.icon] || Shield,
  }))

  return (
    <section className="py-32 relative overflow-hidden">
      <div className="absolute inset-0">
        <div className="absolute top-1/4 left-0 w-full h-px bg-linear-to-r from-transparent via-primary-500/50 to-transparent" />
        <div className="absolute bottom-1/4 left-0 w-full h-px bg-linear-to-r from-transparent via-accent-500/50 to-transparent" />
      </div>

      <div className="container mx-auto px-6 relative z-10" ref={ref}>
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          animate={inView ? { opacity: 1, y: 0 } : {}}
          className="text-center mb-20"
        >
          <h2 className="text-4xl md:text-6xl font-bold mb-6">
            {security.heading}
            <span className="gradient-text block mt-2">{security.highlight}</span>
          </h2>
          <p className="text-xl text-gray-400 max-w-3xl mx-auto">
            {security.description}
          </p>
        </motion.div>


        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-8">
          {features.map((feature, index) => (
            <motion.div
              key={index}
              initial={{ opacity: 0, y: 50 }}
              animate={inView ? { opacity: 1, y: 0 } : {}}
              transition={{ duration: 0.6, delay: index * 0.1 }}
              className="group"
            >
              <div className="glass rounded-2xl p-8 h-full border border-white/10 hover:border-primary-500/50 transition-all hover-lift">
                <div className="h-36 mb-6 -mx-2 rounded-xl overflow-hidden border border-white/5 group-hover:border-primary-500/30 transition-colors">
                  <CardArt icon={security.items[index].icon} />
                </div>
                <h3 className="text-2xl font-bold mb-4 text-white">{feature.title}</h3>
                <p className="text-gray-400 mb-6 leading-relaxed">{feature.description}</p>
                <div className="space-y-2">
                  {feature.capabilities.map((capability, idx) => (
                    <div key={idx} className="flex items-center space-x-2">
                      <div className="w-1.5 h-1.5 rounded-full bg-linear-to-r from-primary-400 to-accent-400" />
                      <span className="text-sm text-gray-300">{capability}</span>
                    </div>
                  ))}
                </div>
              </div>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  )
}

export default SecurityFeatures
