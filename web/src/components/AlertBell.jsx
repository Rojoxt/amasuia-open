import { useContext, useEffect, useState } from 'react'
import { CitizenPortal } from '../lib/portalContext'
import { useNavigate } from 'react-router-dom'
import { Bell } from 'lucide-react'

import { vigilanciaAPI } from '../services/api'
import { isStaffToken } from '../lib/jwt'
import useStore from '../store/useStore'

// Campana de alertas del navbar: icono con badge rojo y conteo de
// alertas sin acusar. Polling ligero cada 60s — vive en el navbar,
// no en el menú de perfil.
export default function AlertBell() {
  const [unseen, setUnseen] = useState(0)
  const navigate = useNavigate()
  const { token } = useStore()
  // Staff: su campana es la del header del dashboard (abre el panel
  // lateral); esta solo aplica a la intranet ciudadana (/alertas).
  const citizen = useContext(CitizenPortal)
  const isStaff = !citizen && isStaffToken(token)

  useEffect(() => {
    if (!token || isStaff) return
    let alive = true
    // Solo cuentan las que el usuario puede acusar: 'sent'/'delivered'.
    // 'failed'/'queued' no son notificaciones visibles; 'acked' ya visto.
    const poll = () =>
      vigilanciaAPI.getMyAlerts()
        .then(r => {
          if (alive) setUnseen(r.data.filter(a => ['sent', 'delivered'].includes(a.status)).length)
        })
        .catch(() => {})
    poll()
    const t = setInterval(poll, 60000)
    return () => { alive = false; clearInterval(t) }
  }, [token, isStaff])

  if (isStaff) return null

  return (
    <button
      onClick={() => navigate('/alertas')}
      className="relative p-2 rounded-lg text-gray-300 hover:text-white hover:bg-white/10 transition"
      title="Alertas"
      aria-label={`Alertas${unseen > 0 ? ` — ${unseen} sin leer` : ''}`}
    >
      <Bell className="w-5 h-5" />
      {unseen > 0 && (
        <span className="absolute -top-0.5 -right-0.5 inline-flex items-center justify-center min-w-4 h-4 px-1 rounded-full bg-red-500 text-[10px] font-bold text-white">
          {unseen > 9 ? '9+' : unseen}
        </span>
      )}
    </button>
  )
}
