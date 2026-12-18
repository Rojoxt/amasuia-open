import { motion } from 'framer-motion'
import { Video, MessageCircle } from 'lucide-react'
import { Section, SectionTitle } from './shared'
import { stagger, item } from './anim'
import { useTranslations } from '../../lib/translations'

// La historia del robo: mockup de chat WhatsApp con video que "no prueba
// nada" → la tesis de toda la charla.
const LaunchStory = ({ language }) => {
  const t = useTranslations(language).lanzamiento.story

  return (
    <Section id="historia">
      <SectionTitle title={t.title} description={t.description} />

      <div className="grid lg:grid-cols-2 gap-12 items-center max-w-6xl mx-auto">
        {/* Mockup WhatsApp */}
        <motion.div
          variants={stagger}
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true, margin: '-80px' }}
          className="glass rounded-3xl p-6 border border-white/10 max-w-md mx-auto w-full"
        >
          <div className="flex items-center gap-3 pb-4 border-b border-white/10 mb-4">
            <div className="w-10 h-10 rounded-full bg-emerald-500/20 flex items-center justify-center">
              <MessageCircle className="w-5 h-5 text-emerald-400" />
            </div>
            <div>
              <div className="font-semibold text-sm">{t.chatName}</div>
              <div className="text-xs text-gray-500">{t.chatTime}</div>
            </div>
          </div>

          <motion.div variants={item} className="bg-white/5 rounded-2xl rounded-tl-sm p-3 mb-3 max-w-[85%]">
            <div className="rounded-xl bg-zinc-800 h-40 flex items-center justify-center mb-2 relative overflow-hidden">
              <Video className="w-10 h-10 text-gray-600" />
              <div className="absolute inset-0 scan-line" />
              <span className="absolute bottom-2 right-2 text-[10px] text-gray-500 font-mono">
                video_0314.mp4
              </span>
            </div>
            <p className="text-sm text-gray-300">{t.chatMsg1}</p>
          </motion.div>

          <motion.div variants={item} className="bg-primary-500/10 border border-primary-500/20 rounded-2xl rounded-tr-sm p-3 ml-auto max-w-[85%]">
            <p className="text-sm text-gray-200">{t.chatMsg2}</p>
          </motion.div>
        </motion.div>

        {/* La tesis */}
        <motion.div
          initial={{ opacity: 0, x: 40 }}
          whileInView={{ opacity: 1, x: 0 }}
          viewport={{ once: true, margin: '-80px' }}
          transition={{ duration: 0.8, ease: [0.22, 1, 0.36, 1] }}
        >
          <p className="text-xl text-gray-400 leading-relaxed mb-8">{t.lead}</p>
          <p className="text-3xl md:text-4xl font-bold leading-snug">
            {t.thesis[0]}{' '}
            <span className="gradient-text">{t.thesis[1]}</span>
          </p>
        </motion.div>
      </div>
    </Section>
  )
}

export default LaunchStory
