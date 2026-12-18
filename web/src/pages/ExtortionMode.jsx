import { motion } from 'framer-motion'
import { Shield, AlertTriangle, Eye, Lock, Zap, Phone, MapPin, Camera, Clock, Users } from 'lucide-react'
import Navbar from '../components/Navbar'
import Footer from '../components/Footer'
import useStore from '../store/useStore'
import { useTranslations } from '../lib/translations'

const iconMap = {
  AlertTriangle,
  Eye,
  Lock,
  Zap,
  Phone,
  MapPin,
  Camera,
  Clock,
  Users,
}

const ExtortionMode = () => {
  const { language } = useStore()
  const t = useTranslations(language)
  const content = t.extortionMode

  return (
    <div className="min-h-screen bg-linear-to-br from-canvas via-surface to-canvas text-white">
      <Navbar />

      <header className="pt-32 pb-20 px-6">
        <div className="max-w-4xl mx-auto text-center">
          <motion.div
            initial={{ opacity: 0, scale: 0.9 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.6 }}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-red-500/10 border border-red-500/30 text-sm uppercase tracking-wide text-red-300 mb-6"
          >
            <AlertTriangle className="w-5 h-5 animate-pulse" />
            {content.badge}
          </motion.div>
          <motion.h1
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.2 }}
            className="text-4xl md:text-5xl font-bold leading-tight"
          >
            {content.title}
          </motion.h1>
          <motion.p
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.4 }}
            className="mt-4 text-lg text-gray-300"
          >
            {content.subtitle}
          </motion.p>
        </div>
      </header>

      <section className="px-6 pb-16">
        <div className="max-w-6xl mx-auto">
          <motion.div
            initial={{ opacity: 0 }}
            whileInView={{ opacity: 1 }}
            viewport={{ once: true }}
            transition={{ duration: 0.8 }}
            className="mb-12 text-center"
          >
            <h2 className="text-3xl font-bold mb-4">{content.featuresTitle}</h2>
            <p className="text-gray-300 max-w-2xl mx-auto">
              {content.featuresDescription}
            </p>
          </motion.div>

          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-8">
            {content.features.map((feature, index) => {
              const Icon = iconMap[feature.icon] || AlertTriangle
              return (
                <motion.div
                  key={feature.title}
                  initial={{ opacity: 0, y: 30 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true }}
                  transition={{ duration: 0.5, delay: index * 0.1 }}
                  className="glass p-6 rounded-2xl border border-white/10 hover:border-red-500/40 transition group"
                >
                  <div className="flex items-start gap-4">
                    <div className={`p-3 rounded-xl bg-zinc-800/50 ${feature.color} group-hover:scale-110 transition`}>
                      <Icon className="w-6 h-6" />
                    </div>
                    <div className="flex-1">
                      <h3 className="text-lg font-semibold mb-2">{feature.title}</h3>
                      <p className="text-sm text-gray-300 leading-relaxed">{feature.description}</p>
                    </div>
                  </div>
                </motion.div>
              )
            })}
          </div>
        </div>
      </section>

      <section className="px-6 pb-16">
        <div className="max-w-5xl mx-auto">
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            whileInView={{ opacity: 1, scale: 1 }}
            viewport={{ once: true }}
            transition={{ duration: 0.6 }}
            className="glass rounded-3xl p-8 md:p-12 border border-red-500/20 bg-linear-to-br from-red-950/20 to-orange-950/20"
          >
            <div className="flex items-start gap-4 mb-6">
              <Shield className="w-10 h-10 text-red-400 animate-pulse" />
              <div>
                <h2 className="text-2xl font-bold mb-2">{content.warningTitle}</h2>
                <p className="text-gray-300 leading-relaxed">
                  {content.warningText}
                </p>
              </div>
            </div>
            <div className="grid md:grid-cols-2 gap-6 mt-8">
              {content.warningBenefits?.map((benefit) => {
                const BenefitIcon = iconMap[benefit.icon] || Camera
                return (
                  <div key={benefit.title} className="flex items-start gap-3">
                    <BenefitIcon className={`w-5 h-5 mt-1 ${benefit.color || 'text-emerald-400'}`} />
                    <div>
                      <h4 className={`font-semibold mb-1 ${benefit.colorText || 'text-emerald-300'}`}>
                        {benefit.title}
                      </h4>
                      <p className="text-sm text-gray-300">{benefit.description}</p>
                    </div>
                  </div>
                )
              })}
            </div>
          </motion.div>
        </div>
      </section>

      <section className="px-6 pb-24">
        <div className="max-w-5xl mx-auto">
          <motion.div
            initial={{ opacity: 0 }}
            whileInView={{ opacity: 1 }}
            viewport={{ once: true }}
            transition={{ duration: 0.8 }}
            className="mb-12 text-center"
          >
            <h2 className="text-3xl font-bold mb-4">{content.benefitsTitle}</h2>
          </motion.div>

          <div className="space-y-6">
            {content.benefits.map((benefit, index) => (
              <motion.div
                key={benefit.title}
                initial={{ opacity: 0, x: -30 }}
                whileInView={{ opacity: 1, x: 0 }}
                viewport={{ once: true }}
                transition={{ duration: 0.5, delay: index * 0.15 }}
                className="glass p-6 rounded-2xl border border-white/10"
              >
                <h3 className="text-xl font-semibold mb-2 text-red-300">{benefit.title}</h3>
                <p className="text-gray-300 leading-relaxed">{benefit.description}</p>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      <section className="px-6 pb-24">
        <div className="max-w-4xl mx-auto text-center">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.6 }}
            className="glass rounded-3xl p-8 md:p-12 border border-white/10"
          >
            <AlertTriangle className="w-12 h-12 text-red-400 mx-auto mb-4 animate-pulse" />
            <h2 className="text-2xl font-bold mb-4">{content.ctaTitle}</h2>
            <p className="text-gray-300 mb-6 leading-relaxed">
              {content.ctaDescription}
            </p>
            <div className="flex flex-col sm:flex-row gap-4 justify-center">
              <a
                href="/#contact"
                className="px-8 py-3 rounded-full bg-linear-to-r from-red-600 to-orange-600 text-white font-semibold hover:shadow-lg hover:shadow-red-500/40 transition"
              >
                {content.ctaButton}
              </a>
              <a
                href="mailto:soporte@yachai.pe?subject=Emergencia%20Modo%20Extorsión"
                className="px-8 py-3 rounded-full glass border border-white/10 text-white font-semibold hover:bg-white/5 transition"
              >
                {content.ctaPhone}
              </a>
            </div>
          </motion.div>
        </div>
      </section>

      <Footer />
    </div>
  )
}

export default ExtortionMode
