import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bell, CheckCheck, MessageSquare, Users } from 'lucide-react'
import toast from 'react-hot-toast'

import IntranetNavbar from '../components/IntranetNavbar'
import Spinner from '../components/Spinner'
import EmptyState from '../components/EmptyState'
import { vigilanciaAPI } from '../services/api'

const SEVERITY = {
  low: 'bg-gray-500/20 text-gray-300',
  med: 'bg-yellow-500/20 text-yellow-300',
  high: 'bg-orange-500/20 text-orange-300',
  critical: 'bg-red-500/20 text-red-300',
}

const CHANNEL = { whatsapp: 'WhatsApp', email: 'Email', push: 'Push', websocket: 'App' }

export default function Alertas() {
  const [alerts, setAlerts] = useState([])
  const [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  const load = () =>
    vigilanciaAPI.getMyAlerts()
      .then(r => setAlerts(r.data))
      .catch(() => toast.error('No se pudieron cargar las alertas'))
      .finally(() => setLoading(false))

  useEffect(() => { load() }, [])

  const ack = async (id) => {
    try {
      await vigilanciaAPI.acknowledgeAlert(id)
      setAlerts(alerts.map(a => a.id === id ? { ...a, status: 'acked' } : a))
    } catch {
      toast.error('No se pudo marcar como vista')
    }
  }

  // Pendiente de acusar = entregada al usuario; 'failed'/'queued' no
  // son visibles y 'acked' ya se vio.
  const pending = alerts.filter(a => ['sent', 'delivered'].includes(a.status)).length

  return (
    <div className="min-h-screen bg-linear-to-br from-slate-950 via-slate-900 to-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-3xl mx-auto px-4 pt-32 pb-20">
        <h1 className="text-3xl font-bold mb-2 flex items-center gap-3">
          <Bell className="w-7 h-7 text-primary-400" /> Alertas
          {pending > 0 && (
            <span className="text-sm px-2.5 py-0.5 rounded-full bg-red-500/20 text-red-300">{pending} nuevas</span>
          )}
        </h1>
        <p className="text-sm text-gray-400 mb-6">
          Notificaciones que el sistema te envió por cada incidencia en tu sitio.
        </p>

        {loading ? (
          <Spinner className="py-10" />
        ) : alerts.length === 0 ? (
          <EmptyState
            icon={Bell}
            title="Sin alertas todavía"
            hint="Cuando tus cámaras detecten algo relevante, te avisamos aquí y por WhatsApp."
            className="p-8"
          />
        ) : (
          <div className="space-y-3">
            {alerts.map(a => (
              <div key={a.id}
                className={`glass rounded-2xl p-5 border flex items-center justify-between gap-4 ${
                  a.status === 'acked' ? 'border-white/5 opacity-60' : 'border-white/10'
                }`}>
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-medium truncate">{a.message || (a.incident_id ? `Incidencia #${a.incident_id}` : 'Aviso del sistema')}</span>
                    {a.severity && (
                      <span className={`text-xs px-2 py-0.5 rounded-full ${SEVERITY[a.severity] || SEVERITY.low}`}>
                        {a.severity}
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-gray-500 mt-1 flex items-center gap-2">
                    <MessageSquare className="w-3 h-3" />
                    {CHANNEL[a.channel] || a.channel}
                    {a.incident_id ? ` · incidente #${a.incident_id}` : ''} ·{' '}
                    {a.sent_at ? new Date(a.sent_at).toLocaleString('es-PE') : 'pendiente'}
                  </p>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  {(a.payload?.type === 'retro_consent' || a.payload?.type === 'retro_result') && (
                    <button
                      onClick={() => {
                        if (a.status !== 'acked') ack(a.id)
                        navigate('/mi-cuenta')
                      }}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-primary-500/20 border border-primary-500/40 text-xs text-primary-200 hover:bg-primary-500/30 transition whitespace-nowrap">
                      <Users className="w-3.5 h-3.5" />
                      {a.payload.type === 'retro_consent' ? 'Decidir en Mi Cuenta' : 'Ver resultados'}
                    </button>
                  )}
                  {a.status !== 'acked' && (
                    <button onClick={() => ack(a.id)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white/5 border border-white/10 text-xs text-primary-300 hover:bg-white/10 transition whitespace-nowrap">
                      <CheckCheck className="w-3.5 h-3.5" /> Marcar vista
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
