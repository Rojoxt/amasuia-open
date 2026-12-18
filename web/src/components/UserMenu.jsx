import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { UserCircle, ChevronDown, Settings, User, MessageSquare, LogOut, ShieldCheck } from 'lucide-react'
import toast from 'react-hot-toast'

import { decodeJwt, isPlatformToken, isSuperAdmin } from '../lib/jwt'
import { logoutSession, vigilanciaAPI } from '../services/api'
import useStore from '../store/useStore'

// Menú de usuario compartido: chip "icono + nombre" con dropdown
// Perfil / Configuración / Soporte / Cerrar sesión. Las alertas viven
// en la campana del navbar (AlertBell), no aquí.
// Mismo componente en la intranet ciudadana y el panel policial.
export default function UserMenu({ flat = false }) {
  const [open, setOpen] = useState(false)
  const [displayName, setDisplayName] = useState('')
  const ref = useRef(null)
  const navigate = useNavigate()
  const { token, user, logout } = useStore()
  const claims = decodeJwt(token) || {}
  const isPlatform = isPlatformToken(token)

  // Nombre visible del perfil vigilancia — fallbacks: identity → claims
  useEffect(() => {
    if (!token) return
    let alive = true
    vigilanciaAPI.getMyProfile()
      .then(r => { if (alive && r.data?.display_name) setDisplayName(r.data.display_name) })
      .catch(() => {})
    return () => { alive = false }
  }, [token])

  // Cierra al hacer click fuera
  useEffect(() => {
    if (!open) return
    const close = (e) => {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false)
    }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [open])

  const name = displayName
    || (user?.first_name ? [user.first_name, user.last_name].filter(Boolean).join(' ') : null)
    || user?.username || claims.preferred_username || claims.email?.split('@')[0] || 'Cuenta'

  const handleLogout = () => {
    logoutSession()
    logout()
    toast.success('Sesión cerrada')
    navigate('/login')
  }

  const go = (to) => {
    setOpen(false)
    navigate(to)
  }

  const items = (
    <>
      <button onClick={() => go('/perfil')}
        className={flat
          ? 'flex items-center gap-3 py-2 text-sm text-gray-300 hover:text-white transition'
          : 'w-full flex items-center gap-3 px-4 py-2.5 text-sm text-gray-300 hover:text-white hover:bg-white/5 transition'}>
        <User className="w-4 h-4 text-primary-400" /> Perfil
      </button>
      {isSuperAdmin(token) && (
        <button type="button" onClick={() => go('/mi-cuenta')}
          className={`flex w-full items-center gap-3 py-2.5 text-sm text-gray-300 hover:text-white ${flat ? '' : 'px-4 hover:bg-white/5'}`}>
          <User className="w-4 h-4 text-primary-400" /> Mis cámaras
        </button>
      )}
      {isPlatform && (
        <button onClick={() => go('/admin')}
          className={flat
            ? 'flex items-center gap-3 py-2 text-sm text-gray-300 hover:text-white transition'
            : 'w-full flex items-center gap-3 px-4 py-2.5 text-sm text-gray-300 hover:text-white hover:bg-white/5 transition'}>
          <ShieldCheck className="w-4 h-4 text-primary-400" /> Administración
        </button>
      )}
      <button onClick={() => go('/configuracion')}
        className={flat
          ? 'flex items-center gap-3 py-2 text-sm text-gray-300 hover:text-white transition'
          : 'w-full flex items-center gap-3 px-4 py-2.5 text-sm text-gray-300 hover:text-white hover:bg-white/5 transition'}>
        <Settings className="w-4 h-4 text-primary-400" /> Configuración
      </button>
      <button onClick={() => go('/soporte')}
        className={flat
          ? 'flex items-center gap-3 py-2 text-sm text-gray-300 hover:text-white transition'
          : 'w-full flex items-center gap-3 px-4 py-2.5 text-sm text-gray-300 hover:text-white hover:bg-white/5 transition'}>
        <MessageSquare className="w-4 h-4 text-primary-400" /> Chat
      </button>
      <div className={flat ? 'my-1 border-t border-white/10' : 'my-1 border-t border-white/10'} />
      <button onClick={handleLogout}
        className={flat
          ? 'flex items-center gap-3 py-2 text-sm text-red-300 hover:text-red-200 transition'
          : 'w-full flex items-center gap-3 px-4 py-2.5 text-sm text-red-300 hover:text-red-200 hover:bg-red-500/10 transition'}>
        <LogOut className="w-4 h-4" /> Cerrar sesión
      </button>
    </>
  )

  if (flat) {
    return <div className="flex flex-col">{items}</div>
  }

  return (
    <div className="relative" ref={ref}>
      <button
        onClick={() => setOpen(o => !o)}
        className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-white/5 border border-white/10 text-sm text-gray-200 hover:text-white hover:bg-white/10 transition"
      >
        <UserCircle className="w-5 h-5 text-primary-400" />
        <span className="max-w-16 sm:max-w-32 truncate">{name}</span>
        <ChevronDown className={`w-4 h-4 transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <div className="absolute right-0 mt-2 w-52 rounded-xl border border-white/10 bg-surface max-h-[calc(100dvh-6rem)] overflow-y-auto shadow-xl py-2 z-50">
          {items}
        </div>
      )}
    </div>
  )
}
