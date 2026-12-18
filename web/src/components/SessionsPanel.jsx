import { useEffect, useState } from 'react'
import { MonitorSmartphone } from 'lucide-react'
import toast from 'react-hot-toast'

import { authAPI } from '../services/api'
import Spinner from './Spinner'

// Sesiones/dispositivos activos en identity-service con revocación
// por sesión. Vive en /configuracion (parte "seguridad" de ajustes).
export default function SessionsPanel() {
  const [sessions, setSessions] = useState(null)
  const [showAll, setShowAll] = useState(false)

  useEffect(() => {
    authAPI.getSessions()
      .then(r => setSessions(Array.isArray(r.data) ? r.data : r.data?.sessions || []))
      .catch(() => setSessions([]))
  }, [])

  const revoke = async (id) => {
    try {
      await authAPI.revokeSession(id)
      setSessions(s => s.filter(x => (x.id || x.session_id) !== id))
      toast.success('Sesión cerrada en ese dispositivo')
    } catch {
      toast.error('No se pudo revocar la sesión')
    }
  }

  return (
    <div className="glass rounded-2xl p-6 border border-white/10">
      <h2 className="text-lg font-semibold mb-1 flex items-center gap-2">
        <MonitorSmartphone className="w-5 h-5 text-primary-400" /> Sesiones activas
      </h2>
      <p className="text-xs text-gray-500 mb-4">
        Dispositivos con sesión abierta en tu cuenta. Cierra los que no reconozcas.
      </p>
      {sessions === null ? (
        <Spinner size="sm" className="py-2" />
      ) : sessions.length === 0 ? (
        <p className="text-xs text-gray-500">No se pudo cargar el listado (o solo queda esta sesión).</p>
      ) : (
        <div className="space-y-2">
          {(showAll ? sessions : sessions.slice(0, 3)).map((s) => {
            const sid = s.id || s.session_id
            return (
              <div key={sid} className="flex items-center justify-between rounded-lg p-3 bg-white/5 border border-white/10 text-sm">
                <div>
                  <p className="font-medium">{s.user_agent || s.device || 'Dispositivo'}</p>
                  <p className="text-xs text-gray-500">
                    {s.ip_address || s.ip || ''}{s.created_at ? ` · desde ${new Date(s.created_at).toLocaleDateString()}` : ''}
                  </p>
                </div>
                <button onClick={() => revoke(sid)}
                  className="text-xs text-red-300 hover:bg-red-500/10 px-3 py-1.5 rounded-lg transition">
                  Cerrar sesión
                </button>
              </div>
            )
          })}
          {sessions.length > 3 && (
            <button onClick={() => setShowAll(o => !o)}
              className="w-full text-xs text-primary-300 hover:text-white py-1.5 rounded-lg border border-white/10 hover:bg-white/5 transition">
              {showAll ? 'Ver menos' : `Ver más (${sessions.length - 3} sesiones)`}
            </button>
          )}
        </div>
      )}
    </div>
  )
}
