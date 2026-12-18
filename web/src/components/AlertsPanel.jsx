import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bell, AlertTriangle, Clock, ChevronRight } from 'lucide-react'
import { vigilanciaAPI } from '../services/api'
import Spinner from './Spinner'
import { formatTime, getIncidentTypeLabel, getSeverityColor, getStatusLabel } from '../lib/utils'

// Feed de novedades del panel policial: incidentes abiertos más
// recientes dentro del scope del operador (distrito + opt-in).
// Antes consumía /alerts/my-alerts/ — endpoint CIUDADANO que filtra
// por Site.owner_user_id, así que para staff el panel salía siempre
// vacío. Para el operador lo útil es "qué entró nuevo al tablero".
const POLL_MS = 30000

export default function AlertsPanel() {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  const load = async (initial = false) => {
    if (initial) setLoading(true)
    try {
      const { data } = await vigilanciaAPI.getActiveIncidents({
        sort: 'opened_at',
        limit: 15,
      })
      setItems(data)
    } catch {
      // silencioso — el sidebar de incidentes ya muestra errores de red
    } finally {
      if (initial) setLoading(false)
    }
  }

  useEffect(() => {
    load(true)
    const t = setInterval(() => load(false), POLL_MS)
    return () => clearInterval(t)
  }, [])

  return (
    <div className="h-full flex flex-col">
      {/* Header */}
      <div className="p-4 bg-white/5 border-b border-white/10">
        <h2 className="font-bold text-white flex items-center">
          <Bell className="w-5 h-5 mr-2 text-accent-400" />
          Novedades
        </h2>
        <p className="text-[11px] text-gray-500 mt-0.5">
          Incidentes abiertos más recientes en tu jurisdicción
        </p>
      </div>

      <div className="flex-1 overflow-y-auto custom-scrollbar">
        {loading ? (
          <div className="p-8 flex justify-center">
            <Spinner />
          </div>
        ) : items.length === 0 ? (
          <div className="p-8 text-center text-gray-400">
            <Bell className="w-12 h-12 mx-auto mb-3 text-gray-400" />
            <p className="text-sm">Sin incidentes abiertos</p>
            <p className="text-[11px] text-gray-500 mt-1">
              Los nuevos incidentes de tu jurisdicción aparecen aquí en
              tiempo casi real.
            </p>
          </div>
        ) : (
          <div className="divide-y divide-white/5">
            {items.map((inc) => (
              <button
                key={inc.id}
                onClick={() => navigate(`/incidents/${inc.id}`)}
                className="w-full text-left p-4 hover:bg-white/5 transition"
              >
                <div className="flex items-center justify-between mb-1">
                  <div className="flex items-center min-w-0">
                    <AlertTriangle className="w-4 h-4 text-orange-400 mr-2 shrink-0" />
                    <span className="font-medium text-white truncate">
                      {getIncidentTypeLabel(inc.kind)} #{inc.id}
                    </span>
                  </div>
                  <span className={`ml-2 px-2 py-0.5 rounded text-[10px] font-medium shrink-0 ${getSeverityColor(inc.severity)}`}>
                    {inc.severity}
                  </span>
                </div>
                <p className="text-sm text-gray-300 line-clamp-1">
                  {inc.site_name || `Sitio #${inc.site_id}`}
                  {inc.description ? ` — ${inc.description}` : ''}
                </p>
                <div className="flex items-center justify-between text-xs text-gray-400 mt-1.5">
                  <div className="flex items-center">
                    <Clock className="w-3 h-3 mr-1" />
                    {formatTime(inc.opened_at)}
                  </div>
                  <span className="flex items-center text-primary-400">
                    {getStatusLabel(inc.status)}
                    <ChevronRight className="w-3.5 h-3.5 ml-0.5" />
                  </span>
                </div>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
