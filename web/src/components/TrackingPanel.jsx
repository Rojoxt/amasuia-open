import { Radio, Users, Gauge } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import useStore from '../store/useStore'
import { formatTime } from '../lib/utils'

// Panel de rastreo federado (T73): sesiones activas del motor de
// tracking con su estado derivado — velocidad/modo inferidos, último
// punto, radio alcanzable vivo y handoff sugerido a otras cámaras.
const MODE_LABELS = { foot: 'A pie', moto: 'Moto/bici', auto: 'Vehículo' }

function SessionCard({ session, onFocus }) {
  const attrs = session.subject_attrs || {}
  const cls = attrs.class === 'vehicle' ? 'Vehículo' : 'Persona'
  const kmh = session.speed_mps ? (session.speed_mps * 3.6).toFixed(1) : null
  return (
    <button
      onClick={() => onFocus(session)}
      className="w-full text-left rounded-lg p-3 bg-white/5 border border-orange-500/30 hover:border-orange-400/60 transition"
    >
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold text-orange-300 flex items-center gap-1.5">
          <Radio className="w-4 h-4" /> Incidente #{session.incident_id}
        </span>
        <span className="text-[10px] text-gray-400">{formatTime(session.started_at)}</span>
      </div>
      <p className="text-xs text-gray-300 mt-1">
        {cls}{attrs.color ? ` · ${attrs.color}` : ''}
        {session.mode ? ` · ${MODE_LABELS[session.mode] || session.mode}` : ''}
      </p>
      <div className="mt-2 grid grid-cols-3 gap-1 text-[10px] text-gray-400">
        <span className="flex items-center gap-1">
          <Gauge className="w-3 h-3" />{kmh ? `${kmh} km/h` : '—'}
        </span>
        <span>{session.points?.length ?? 0} puntos</span>
        <span>{(session.suggested_cams || []).length} handoff</span>
      </div>
      {session.reachable_radius_m != null && (
        <p className="text-[10px] text-amber-300/80 mt-1">
          radio alcanzable ~{session.reachable_radius_m} m
          {session.candidates?.length ? ` · ${session.candidates.length} candidatos` : ''}
        </p>
      )}
    </button>
  )
}

export default function TrackingPanel() {
  const { trackingSessions, setMapCenter, setMapZoom } = useStore()
  const navigate = useNavigate()
  const active = (trackingSessions || []).filter(s => s.status === 'active')

  const focus = (s) => {
    const loc = s.last_seen?.coordinates
    if (loc) {
      setMapCenter([loc[1], loc[0]])
      setMapZoom(15)
    }
    navigate(`/incidents/${s.incident_id}`)
  }

  if (active.length === 0) {
    return (
      <div className="p-6 text-center text-sm text-gray-400 space-y-2">
        <Radio className="w-6 h-6 mx-auto text-gray-600" />
        <p>Sin sesiones de rastreo activas</p>
        <p className="text-[11px] text-gray-500">
          Se inician desde el detalle de un incidente abierto
        </p>
      </div>
    )
  }

  return (
    <div className="p-3 space-y-2 overflow-y-auto h-full">
      <p className="text-[10px] text-gray-500 flex items-center gap-1 px-1">
        <Users className="w-3 h-3" /> Solo cámaras con opt-in municipal participan
      </p>
      {active.map(s => <SessionCard key={s.id} session={s} onFocus={focus} />)}
    </div>
  )
}
