import { CalendarClock, MapPin, ArrowRight, FlaskConical } from 'lucide-react'
import useStore from '../store/useStore'
import { useTranslations } from '../lib/translations'

// URL pública del evento de presentación del piloto (registro externo).
export const PILOT_EVENT_URL =
  'https://jairmanrique.com/eventos/a70d2072-1dae-46b1-b2a4-5691e0982728'

// Panel "periodo de Piloto": se usa dentro del modal del navbar y como
// contenido de la página /registro mientras el registro abierto está
// cerrado — el onboarding real del piloto pasa por /conectar-camara.
export default function PilotNotice() {
  const { language } = useStore()
  const t = useTranslations(language)
  const p = t.pilot

  return (
    <div className="bg-surface rounded-3xl px-5 py-8 sm:px-8 border border-white/10 text-center max-w-md w-full">
      <div className="inline-flex items-center justify-center w-14 h-14 rounded-2xl bg-linear-to-br from-primary-500 to-accent-500 mb-4 alert-glow">
        <FlaskConical className="w-7 h-7 text-white" />
      </div>
      <span className="block text-xs uppercase tracking-wide text-primary-300 mb-2">
        {p.badge}
      </span>
      <h2 className="text-2xl font-bold text-white">{p.title}</h2>
      <p className="mt-3 text-sm text-gray-300 leading-relaxed">{p.description}</p>

      <div className="mt-5 space-y-2 text-sm text-gray-200">
        <p className="flex items-center justify-center gap-2">
          <CalendarClock className="w-4 h-4 text-primary-400 shrink-0" />
          {p.eventWhen}
        </p>
        <p className="flex items-center justify-center gap-2">
          <MapPin className="w-4 h-4 text-primary-400 shrink-0" />
          {p.eventWhere}
        </p>
      </div>

      <a
        href={PILOT_EVENT_URL}
        target="_blank"
        rel="noopener noreferrer"
        className="mt-6 inline-flex items-center justify-center gap-2 w-full px-6 py-3 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-white font-semibold hover:shadow-lg hover:shadow-primary-500/50 transition-all"
      >
        {p.cta}
        <ArrowRight className="w-4 h-4" />
      </a>
    </div>
  )
}
