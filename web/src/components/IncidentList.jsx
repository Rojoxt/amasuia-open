import { useEffect, useState } from 'react'
import { Clock, MapPin, AlertCircle } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import EmptyState from './EmptyState'
import { formatTime, getSeverityColor, getIncidentTypeLabel, getStatusLabel } from '../lib/utils'

const SEV_RANK = { critical: 0, high: 1, med: 2, low: 3 }

// Antigüedad con lectura SLA (spec POLICIA-INTERFAZ §3.1): verde <10min
// — dentro del objetivo del piloto; ámbar <30min; rojo en adelante.
function slaChip(openedAt) {
  if (!openedAt) return null
  const mins = Math.max(0, Math.floor((Date.now() - new Date(openedAt).getTime()) / 60000))
  const label = mins < 1 ? 'ahora' : mins < 60 ? `hace ${mins}m` : `hace ${Math.floor(mins / 60)}h${mins % 60 ? ` ${mins % 60}m` : ''}`
  const cls = mins < 10 ? 'text-green-400' : mins < 30 ? 'text-amber-400' : 'text-red-400 font-semibold'
  return { label, cls }
}

const bySeverityThenAge = (a, b) =>
  (SEV_RANK[a.severity] ?? 4) - (SEV_RANK[b.severity] ?? 4)
  || new Date(a.opened_at || 0) - new Date(b.opened_at || 0)

export default function IncidentList({ incidents, onIncidentClick, groupByDistrict = false }) {
  const navigate = useNavigate()
  // Tick de 30s para que las antigüedades SLA se actualicen aunque no
  // lleguen eventos nuevos (con WS conectado no hay polling de datos).
  const [, setTick] = useState(0)
  useEffect(() => {
    const t = setInterval(() => setTick((n) => n + 1), 30000)
    return () => clearInterval(t)
  }, [])
  if (!incidents || incidents.length === 0) {
    return (
      <EmptyState
        icon={AlertCircle}
        title="No hay incidentes activos"
        hint="El sistema está monitoreando. Solo ves incidentes de sitios federados (opt-in del propietario) dentro de los distritos de tu jurisdicción."
        className="m-4 p-6!"
      />
    )
  }

  // Escala (2k+ cámaras): el operador municipal agrupa por distrito
  // para atender por zonas en vez de una lista interminable.
  const groups = groupByDistrict
    ? Object.values(
        incidents.reduce((acc, i) => {
          const k = i.district_code || '—'
          ;(acc[k] = acc[k] || {
            label: i.district_name || (i.district_code ? `Distrito ${i.district_code}` : 'Sin distrito'),
            items: [],
          }).items.push(i)
          return acc
        }, {})
      ).sort((a, b) => b.items.length - a.items.length)
    : [{ label: null, items: [...incidents].sort(bySeverityThenAge) }]

  const renderItem = (incident) => (
        <div
          key={incident.id}
          onClick={() => {
            onIncidentClick(incident)
            navigate(`/incidents/${incident.id}`)
          }}
          className="p-4 hover:bg-white/5 cursor-pointer transition"
        >
          {/* Header */}
          <div className="flex items-start justify-between mb-2">
            <div className="flex-1">
              <h3 className="font-bold text-white">
                {getIncidentTypeLabel(incident.kind)}
              </h3>
              <div className="flex items-center space-x-2 mt-1">
                <span className={`px-2 py-0.5 rounded text-xs font-medium ${getSeverityColor(incident.severity)}`}>
                  {incident.severity}
                </span>
                <span className="text-xs text-gray-400">
                  {getStatusLabel(incident.status)}
                </span>
              </div>
            </div>
            <div className="text-right">
              <div className="flex items-center text-xs text-gray-400">
                <Clock className="w-3 h-3 mr-1" />
                {formatTime(incident.opened_at)}
              </div>
              {(() => {
                const sla = slaChip(incident.opened_at)
                return sla ? <div className={`text-xs mt-1 ${sla.cls}`}>{sla.label}</div> : null
              })()}
              <div className="text-xs text-gray-400 mt-1">
                ID: {incident.id}
              </div>
            </div>
          </div>

          {/* Description */}
          {incident.description && (
            <p className="text-sm text-gray-300 mb-2 line-clamp-2">
              {incident.description}
            </p>
          )}

          {/* Location */}
          {incident.location?.coordinates && (
            <div className="flex items-center text-xs text-gray-400">
              <MapPin className="w-3 h-3 mr-1" />
              <span>
                {incident.location.coordinates[1].toFixed(4)}, {incident.location.coordinates[0].toFixed(4)}
              </span>
            </div>
          )}

          {/* Metadata */}
          <div className="mt-2 flex items-center justify-between text-xs">
            <span className="text-gray-400 truncate">
              {incident.site_name || `Sitio #${incident.site_id}`}
              {incident.detection_camera_name && ` · ${incident.detection_camera_name}`}
            </span>
            <span className="text-accent-400 font-medium shrink-0 ml-2">
              Confianza: {((incident.confidence_score ?? 0) * 100).toFixed(0)}%
            </span>
          </div>
          {(incident.district_name || incident.district_code) && (
            <span className="inline-block mt-1.5 px-2 py-0.5 rounded bg-accent-500/10 text-accent-300 text-[10px] font-medium">
              {incident.district_name || `Distrito ${incident.district_code}`}
            </span>
          )}

          {/* Threat Objects */}
          {incident.threat_objects && incident.threat_objects.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1">
              {incident.threat_objects.slice(0, 3).map((obj, idx) => (
                <span
                  key={idx}
                  className="px-2 py-0.5 bg-red-500/15 text-red-300 rounded text-xs"
                >
                  {obj.class || obj.type}
                </span>
              ))}
              {incident.threat_objects.length > 3 && (
                <span className="px-2 py-0.5 bg-white/10 text-gray-300 rounded text-xs">
                  +{incident.threat_objects.length - 3}
                </span>
              )}
            </div>
          )}

          {/* Tracking indicator */}
          {incident.status === 'tracking' && (
            <div className="mt-2 flex items-center text-xs text-orange-400 font-medium">
              <div className="w-2 h-2 bg-orange-600 rounded-full mr-2 animate-pulse" />
              Rastreando en tiempo real
            </div>
          )}
        </div>
      )

  return (
    <div>
      {groups.map((group) => (
        <div key={group.label || 'all'}>
          {group.label && (
            <div className="sticky top-0 z-10 px-4 py-1.5 bg-slate-800/95 backdrop-blur border-y border-white/10 flex items-center justify-between">
              <span className="text-xs font-semibold text-accent-300 uppercase tracking-wide">
                {group.label}
              </span>
              <span className="text-[10px] text-gray-400">{group.items.length} activos</span>
            </div>
          )}
          <div className="divide-y divide-white/5">
            {[...group.items].sort(bySeverityThenAge).map(renderItem)}
          </div>
        </div>
      ))}
    </div>
  )
}
