import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Shield, User, LogOut, Mail, KeyRound,
} from 'lucide-react'
import toast from 'react-hot-toast'

import IntranetNavbar from '../components/IntranetNavbar'
import ChangePassword from '../components/ChangePassword'
import VerificationPanel from '../components/micuenta/VerificationPanel'
import { authAPI, logoutSession, vigilanciaAPI, waitForSession } from '../services/api'
import { decodeJwt, isStaffToken } from '../lib/jwt'
import useStore from '../store/useStore'

// Perfil unificado: sirve al vecino (portal ciudadano) y a la
// autoridad (panel policial) — la tarjeta cambia de rol y el
// El rol decide el badge de identidad y el retorno del logo.
const ROLE_LABELS = {
  police: 'Policía Nacional', pnp: 'Policía Nacional',
  autoridad: 'Autoridad', serenazgo: 'Serenazgo',
  admin: 'Administrador', platform_admin: 'Administrador',
  superadmin: 'Administrador', amasuia_superadmin: 'Administrador de AmasuIA', operator: 'Operador', staff: 'Staff',
}

export default function Perfil() {
  const navigate = useNavigate()
  const { token, user, setUser, logout } = useStore()
  const isStaff = isStaffToken(token)
  const claims = decodeJwt(token) || {}
  const roles = (claims.roles || (claims.role ? [claims.role] : []))
    .map(r => String(r).toLowerCase())
  const roleLabel = roles.map(r => ROLE_LABELS[r]).find(Boolean)
    || (isStaff ? 'Autoridad' : 'Vecino')

  const [profile, setProfile] = useState(user)
  const [edit, setEdit] = useState({ display_name: '', phone: '' })
  const [saving, setSaving] = useState(false)
  useEffect(() => {
    if (!token) {
      // Espera el bootstrap (cookie amasuia_rt → access token) antes de
      // redirigir — sin ella un F5 mandaba a /login con sesión viva.
      let active = true
      waitForSession().then(() => {
        if (!active || useStore.getState().token) return
        navigate('/login', { replace: true })
      })
      return () => { active = false }
    }
    authAPI.getProfile()
      .then(r => { setProfile(r.data); setUser(r.data) })
      .catch(() => {})
    vigilanciaAPI.getMyProfile()
      .then(r => {
        setEdit({
          display_name: r.data.display_name || '',
          phone: r.data.phone || '',
        })
        // Staff: el perfil de identity no siempre aplica — el perfil
        // de vigilancia (sub/email/roles del JWT) sí cubre a toda
        // autoridad, así que sirve de fallback para la tarjeta.
        setProfile(p => p || { email: r.data.email, username: r.data.sub })
      })
      .catch(() => {})
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token])

  const saveProfile = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      await vigilanciaAPI.updateMyProfile({
        display_name: edit.display_name.trim() || null,
        phone: edit.phone.trim() || null,
      })
      toast.success('Perfil actualizado')
    } catch {
      toast.error('No se pudo guardar el perfil')
    } finally {
      setSaving(false)
    }
  }

  const handleLogout = () => {
    logoutSession()
    logout()
    toast.success('Sesión cerrada')
    navigate('/login')
  }

  const displayName = edit.display_name
    || (profile?.first_name
      ? [profile.first_name, profile.last_name].filter(Boolean).join(' ')
      : profile?.username || claims.preferred_username || claims.email || '—')

  return (
    <div className="min-h-screen bg-linear-to-br from-slate-950 via-slate-900 to-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-3xl mx-auto px-4 pt-32 pb-20 space-y-6">

        {/* Tarjeta de identidad — rol visible de un vistazo */}
        <div className="glass rounded-2xl p-6 border border-white/10">
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-center gap-4">
              <div className={`w-16 h-16 rounded-2xl flex items-center justify-center shrink-0 ${
                isStaff
                  ? 'bg-linear-to-br from-accent-600 to-accent-800'
                  : 'bg-linear-to-br from-primary-500 to-accent-500'}`}>
                {isStaff ? <Shield className="w-8 h-8" /> : <User className="w-8 h-8" />}
              </div>
              <div>
                <h1 className="text-2xl font-bold">{displayName}</h1>
                <p className="text-sm text-gray-400 flex items-center gap-1.5 mt-0.5">
                  <Mail className="w-3.5 h-3.5" />
                  {profile?.email || claims.email || '—'}
                </p>
                <div className="flex items-center gap-2 mt-2">
                  <span className={`text-xs font-medium px-2.5 py-1 rounded-full border ${
                    isStaff
                      ? 'text-accent-300 bg-accent-500/10 border-accent-500/30'
                      : 'text-green-300 bg-green-500/10 border-green-500/30'}`}>
                    {roleLabel}
                  </span>
                  {roles.length > 1 && (
                    <span className="text-xs text-gray-500">
                      +{roles.length - 1} rol{roles.length > 2 ? 'es' : ''}
                    </span>
                  )}
                </div>
              </div>
            </div>
            <button onClick={handleLogout}
              className="shrink-0 inline-flex items-center gap-2 px-4 py-2 rounded-full bg-white/5 border border-white/10 text-sm text-gray-300 hover:text-white hover:bg-red-500/10 hover:border-red-500/30 hover:text-red-300 transition">
              <LogOut className="w-4 h-4" /> Salir
            </button>
          </div>
        </div>

        {/* Datos personales editables — nombre visible y teléfono de
            contacto viven en amasuia-api (el email lo firma identity
            y no es editable aquí) */}
        <div className="glass rounded-2xl p-6 border border-white/10">
          <h2 className="text-lg font-semibold mb-1 flex items-center gap-2">
            <User className="w-5 h-5 text-primary-400" /> Datos personales
          </h2>
          <p className="text-xs text-gray-500 mb-4">
            El nombre visible aparece en tus denuncias y evidencia compartida.
          </p>
          <form onSubmit={saveProfile} className="grid sm:grid-cols-2 gap-3">
            <div className="sm:col-span-2 grid sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] text-gray-500 mb-1">Correo (cuenta)</label>
                <input readOnly value={profile?.email || claims.email || '—'}
                  className="w-full px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-gray-400 outline-none focusable cursor-not-allowed" />
              </div>
              <div>
                <label className="block text-[11px] text-gray-500 mb-1">Usuario / ID</label>
                <input readOnly value={profile?.username || claims.preferred_username || String(claims.sub || '—')}
                  className="w-full px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-gray-400 outline-none focusable cursor-not-allowed" />
              </div>
            </div>
            <input required minLength={2} placeholder="Nombre visible"
              value={edit.display_name}
              onChange={e => setEdit({ ...edit, display_name: e.target.value })}
              className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable" />
            <input placeholder="Teléfono (opcional)" value={edit.phone}
              onChange={e => setEdit({ ...edit, phone: e.target.value })}
              className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable" />
            <button type="submit" disabled={saving}
              className="sm:col-span-2 bg-linear-to-r from-primary-500 to-accent-500 text-white font-medium py-2.5 rounded-full text-sm disabled:opacity-50">
              {saving ? 'Guardando…' : 'Guardar cambios'}
            </button>
          </form>
        </div>

        {/* Verificación ciudadana (teléfono OTP + documento) — es
            parte de la identidad de la cuenta, no un ajuste: por eso
            vive aquí y no en /configuracion. Solo aplica al vecino. */}
        {!isStaff && <VerificationPanel />}

        {/* Contraseña — forma parte de los datos de la cuenta. Las
            sesiones activas y la privacidad municipal van en
            /configuracion. */}
        <ChangePassword />

        {/* Acceso en esta sesión — claims resumidos para transparencia */}
        <div className="glass rounded-2xl p-6 border border-white/10">
          <h2 className="text-lg font-semibold mb-3 flex items-center gap-2">
            <KeyRound className="w-5 h-5 text-primary-400" /> Tu acceso
          </h2>
          <dl className="grid sm:grid-cols-2 gap-x-6 gap-y-2 text-sm">
            <div className="flex justify-between gap-4">
              <dt className="text-gray-500">Cuenta</dt>
              <dd className="text-gray-300 truncate">{claims.sub || '—'}</dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="text-gray-500">Sesión expira</dt>
              <dd className="text-gray-300">
                {claims.exp ? new Date(claims.exp * 1000).toLocaleString() : '—'}
              </dd>
            </div>
            {(claims.products || []).length > 0 && (
              <div className="flex justify-between gap-4">
                <dt className="text-gray-500">Productos</dt>
                <dd className="text-gray-300">{claims.products.join(', ')}</dd>
              </div>
            )}
          </dl>
          <p className="text-xs text-gray-500 mt-4">
            ¿Ves una sesión o acceso que no reconoces? Revisa tus sesiones
            en Configuración y cambia tu contraseña — el resto de
            dispositivos quedan fuera al instante.
          </p>
        </div>
      </div>
    </div>
  )
}
