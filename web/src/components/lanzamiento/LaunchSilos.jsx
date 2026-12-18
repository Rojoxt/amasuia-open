import { motion } from 'framer-motion'
import { Video, Lock, X } from 'lucide-react'
import { Section, SectionTitle } from './shared'
import { stagger, item } from './anim'
import { useTranslations } from '../../lib/translations'

// Silos: cada fabricante encierra su cámara en su nube. Los links entre
// nubes están rotos — "testigos que no pueden declarar".
const LaunchSilos = ({ language }) => {
  const t = useTranslations(language).lanzamiento.silos

  return (
    <Section id="silos" className="bg-surface/40">
      <SectionTitle title={t.title} highlight={t.highlight} description={t.description} />

      <motion.div
        variants={stagger}
        initial="hidden"
        whileInView="visible"
        viewport={{ once: true, margin: '-80px' }}
        className="relative max-w-4xl mx-auto"
      >
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {t.vendors.map((v) => (
            <motion.div key={v} variants={item} className="glass rounded-2xl p-5 border border-white/10 text-center relative">
              <div className="w-12 h-12 mx-auto rounded-xl bg-white/5 border border-white/10 flex items-center justify-center mb-3 relative">
                <Video className="w-6 h-6 text-gray-400" />
                <div className="absolute -top-1.5 -right-1.5 w-5 h-5 rounded-full bg-zinc-800 border border-white/10 flex items-center justify-center">
                  <Lock className="w-3 h-3 text-amber-400" />
                </div>
              </div>
              <div className="text-sm font-semibold text-gray-200">{v}</div>
              <div className="text-[11px] text-gray-500 mt-1">{t.ownCloud}</div>
            </motion.div>
          ))}
        </div>

        {/* Conexiones rotas */}
        <div className="hidden md:flex justify-between items-center px-10 -mt-9 mb-2 relative z-0" aria-hidden="true">
          {[0, 1, 2].map((i) => (
            <div key={i} className="flex items-center gap-1 text-gray-600">
              <div className="w-16 border-t border-dashed border-gray-700" />
              <X className="w-4 h-4 text-red-500/70" />
              <div className="w-16 border-t border-dashed border-gray-700" />
            </div>
          ))}
        </div>

        <motion.p variants={item} className="text-center text-xl text-gray-300 mt-12 font-medium">
          {t.punchline}
        </motion.p>
      </motion.div>
    </Section>
  )
}

export default LaunchSilos
