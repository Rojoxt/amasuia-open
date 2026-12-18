import { motion } from 'framer-motion'
import { CalendarClock, Clock, MapPin, ExternalLink, ArrowRight } from 'lucide-react'
import { Section } from './shared'
import { stagger, item } from './anim'
import { useTranslations } from '../../lib/translations'
import { PILOT_EVENT_URL } from '../PilotNotice'

// Ubicación del evento en Google Maps (Calle Barcelona 240, San Isidro).
const MAPS_URL =
  'https://www.google.com/maps/search/?api=1&query=Calle+Barcelona+240,+San+Isidro,+Lima,+Per%C3%BA'

// Tarjeta del evento de lanzamiento: fecha, hora, lugar con enlace a
// Google Maps y botón de registro externo. Va justo después del hero
// para que sea lo primero accionable de la presentación.
const LaunchEvent = ({ language }) => {
  const t = useTranslations(language).lanzamiento.event

  return (
    <Section id="evento" className="py-16 md:py-20">
      <motion.div
        variants={stagger}
        initial="hidden"
        whileInView="visible"
        viewport={{ once: true, margin: '-80px' }}
        className="max-w-2xl mx-auto glass rounded-3xl border border-primary-500/30 p-8 md:p-10 text-center alert-glow"
      >
        <motion.span
          variants={item}
          className="inline-block text-xs uppercase tracking-widest text-primary-300 mb-3"
        >
          {t.kicker}
        </motion.span>
        <motion.h2 variants={item} className="text-3xl md:text-4xl font-bold mb-8">
          {t.title}
        </motion.h2>

        <motion.div variants={item} className="space-y-4 text-left max-w-md mx-auto">
          <div className="flex items-start gap-3">
            <CalendarClock className="w-5 h-5 text-primary-400 shrink-0 mt-0.5" />
            <div>
              <p className="text-xs uppercase tracking-wide text-gray-500">{t.dateLabel}</p>
              <p className="text-lg font-semibold text-white">{t.date}</p>
            </div>
          </div>
          <div className="flex items-start gap-3">
            <Clock className="w-5 h-5 text-primary-400 shrink-0 mt-0.5" />
            <div>
              <p className="text-xs uppercase tracking-wide text-gray-500">{t.timeLabel}</p>
              <p className="text-lg font-semibold text-white">{t.time}</p>
            </div>
          </div>
          <div className="flex items-start gap-3">
            <MapPin className="w-5 h-5 text-primary-400 shrink-0 mt-0.5" />
            <div>
              <p className="text-xs uppercase tracking-wide text-gray-500">{t.placeLabel}</p>
              <p className="text-lg font-semibold text-white">{t.place}</p>
              <a
                href={MAPS_URL}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-sm text-primary-400 hover:text-primary-300 transition mt-1"
              >
                {t.address} · {t.mapsLabel}
                <ExternalLink className="w-3.5 h-3.5" />
              </a>
            </div>
          </div>
        </motion.div>

        <motion.a
          variants={item}
          href={PILOT_EVENT_URL}
          target="_blank"
          rel="noopener noreferrer"
          whileHover={{ scale: 1.05 }}
          whileTap={{ scale: 0.95 }}
          className="group mt-8 inline-flex items-center justify-center gap-2 px-8 py-4 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-white font-semibold hover:shadow-lg hover:shadow-primary-500/50 transition-all"
        >
          {t.cta}
          <ArrowRight className="w-5 h-5 group-hover:translate-x-1 transition-transform" />
        </motion.a>
      </motion.div>
    </Section>
  )
}

export default LaunchEvent
