import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Settings, Landmark, HeartHandshake } from 'lucide-react'
import toast from 'react-hot-toast'

import IntranetNavbar from '../components/IntranetNavbar'
import SessionsPanel from '../components/SessionsPanel'
import EncryptionPanel from '../components/micuenta/EncryptionPanel'
import { vigilanciaAPI, waitForSession } from '../services/api'
import { evidenceLinkDestination } from '../lib/e2eLink'
import { isStaffToken } from '../lib/jwt'
import { COPY, runBulk } from '../lib/cameraPatterns'
import useStore from '../store/useStore'

// Vista "Configuración": solo ajustes — seguridad (sesiones activas
// con revocación) y privacidad (doble opt-in municipal por sitio).
// La identidad, datos personales y contraseña quedan en /perfil.
export default function Configuracion() {
  const navigate = useNavigate()
  const { token } = useStore()
  const isStaff = isStaffToken(token)
  const [sites, setSites] = useState([])
  const [consentBusy, setConsentBusy] = useState(null)
  const [cameras, setCameras] = useState([])
  const [assistBusy, setAssistBusy] = useState(false)

  useEffect(() => {
    if (!token) {
      let active = true
      waitForSession().then(() => {
        if (!active || useStore.getState().token) return
        const hash = window.location.hash
        navigate(evidenceLinkDestination(hash) ? { pathname: '/login', hash } : '/login',
          { replace: true })
      })
      return () => { active = false }
    }
    if (!isStaff) {
      vigilanciaAPI.getMySites()
        .then(r => setSites(r.data || []))
        .catch(() => {})
      vigilanciaAPI.getMyCameras()
        .then(r => setCameras(Array.isArray(r.data) ? r.data : r.data?.cameras || []))
        .catch(() => {})
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token])

  // Doble opt-in municipal (N6): el propietario decide si sus
  // incidencias aparecen al serenazgo/municipalidad de su distrito.
  const toggleConsent = async (site) => {
    const next = !site.municipal_opt_in
    setConsentBusy(site.id)
    try {
      await vigilanciaAPI.setMunicipalConsent(site.id, next)
      setSites(ss => ss.map(s => s.id === site.id ? { ...s, municipal_opt_in: next } : s))
      toast.success(next
        ? 'Tu municipalidad puede ver las incidencias de este sitio'
        : 'Federación desactivada — solo tú ves tus incidencias')
    } catch {
      toast.error('No se pudo actualizar el consentimiento')
    } finally {
      setConsentBusy(null)
    }
  }

  const assisting = cameras.filter(c => c.assist_reports).length
  const allAssisting = cameras.length > 0 && assisting === cameras.length

  const toggleAssistAll = async () => {
    const next = !allAssisting
    setAssistBusy(true)
    const toastId = 'assist-bulk'
    try {
      const targets = cameras.filter(c => c.assist_reports !== next)
      if (!targets.length) return
      const r = await runBulk(targets,
        c => vigilanciaAPI.updateCamera(c.id, { assist_reports: next }),
        (done, total) => toast.loading(`Actualizando cámaras… ${done}/${total}`, { id: toastId }))
      const failedIds = new Set(r.errors.map(e => e.item.id))
      setCameras(cs => cs.map(c => failedIds.has(c.id) ? c : { ...c, assist_reports: next }))
      toast.success(next
        ? `Ayuda vecinal activada en ${r.done - r.failed} cámaras`
        : `Ayuda vecinal apagada en ${r.done - r.failed} cámaras`, { id: toastId })
    } catch {
      toast.error('No se pudo actualizar la ayuda vecinal', { id: toastId })
    } finally {
      setAssistBusy(false)
    }
  }

  return (
    <div className="min-h-screen bg-linear-to-br from-slate-950 via-slate-900 to-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-3xl mx-auto px-4 pt-32 pb-20 space-y-6">
        <h1 className="text-2xl font-bold flex items-center gap-2">
          <Settings className="w-6 h-6 text-primary-400" /> Configuración
        </h1>

        {/* Seguridad: sesiones/dispositivos activos (la contraseña
            queda en Perfil junto a los datos de la cuenta) */}
        <SessionsPanel />

        {/* Cifrado — panel por sitio (cada sitio tiene su propia
            evidence_pubkey); la verificación de identidad queda en
            /perfil junto a los datos de la cuenta. */}
        {!isStaff && sites.map(s => (
          <div key={s.id}>
            {sites.length > 1 && (
              <p className="text-xs text-gray-500 mb-2 px-1">
                Sitio: {s.name || `#${s.id}`}
              </p>
            )}
            <EncryptionPanel site={s}
              onSiteUpdated={d => setSites(ss => ss.map(x => x.id === s.id ? { ...x, evidence_pubkey: d.evidence_pubkey } : x))} />
          </div>
        ))}

        {/* Red vecinal — activación masiva de assist_reports (issue
            #206). Las cámaras nuevas nacen ayudando por defecto
            (server default desde 0039); aquí el owner lo controla
            de una sola vez para todo su parque. */}
        {!isStaff && cameras.length > 0 && (
          <div className="glass rounded-2xl p-6 border border-white/10">
            <h2 className="text-lg font-semibold mb-1 flex items-center gap-2">
              <HeartHandshake className="w-5 h-5 text-accent-400" /> Red vecinal
            </h2>
            <p className="text-xs text-gray-500 mb-4">
              {COPY.assist.help} Las cámaras nuevas entran ayudando por
              defecto — apaga el interruptor si no quieres participar.
            </p>
            <div className="flex items-center justify-between gap-4 rounded-xl bg-white/5 border border-white/10 px-4 py-3">
              <div className="min-w-0">
                <p className="text-sm font-medium">{COPY.assist.title}</p>
                <p className="text-[11px] text-gray-500">
                  {assisting} de {cameras.length} cámaras ayudando
                </p>
              </div>
              <button type="button" disabled={assistBusy}
                onClick={toggleAssistAll}
                title="Aplica a TODAS tus cámaras de una vez"
                className={`relative shrink-0 w-11 h-6 rounded-full transition-colors disabled:opacity-50 ${
                  allAssisting ? 'bg-accent-500' : 'bg-white/15'}`}>
                <span className={`absolute top-0.5 left-0.5 w-5 h-5 rounded-full bg-white transition-transform ${
                  allAssisting ? 'translate-x-5' : ''}`} />
              </button>
            </div>
          </div>
        )}

        {/* Privacidad — doble opt-in municipal (N6). Sin este control
            el ciudadano no puede activar ni REVOCAR el consentimiento,
            y el "zero-access" del pitch sería solo una promesa. */}
        {!isStaff && sites.length > 0 && (
          <div className="glass rounded-2xl p-6 border border-white/10">
            <h2 className="text-lg font-semibold mb-1 flex items-center gap-2">
              <Landmark className="w-5 h-5 text-primary-400" /> Privacidad
            </h2>
            <p className="text-xs text-gray-500 mb-4">
              Decide si las incidencias de tu sitio pueden ser vistas por el
              serenazgo y la municipalidad de tu distrito. Nunca comparten
              video en vivo ni incidencias de otros distritos.
            </p>
            <div className="space-y-3">
              {sites.map(s => (
                <div key={s.id}
                  className="flex items-center justify-between gap-4 rounded-xl bg-white/5 border border-white/10 px-4 py-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium truncate">{s.name || `Sitio #${s.id}`}</p>
                    <p className="text-[11px] text-gray-500">
                      {s.municipal_opt_in
                        ? 'Federado — tu municipalidad ve tus incidencias'
                        : 'Privado — solo tú ves tus incidencias'}
                    </p>
                  </div>
                  <button type="button" disabled={consentBusy === s.id}
                    onClick={() => toggleConsent(s)}
                    className={`relative shrink-0 w-11 h-6 rounded-full transition-colors disabled:opacity-50 ${
                      s.municipal_opt_in ? 'bg-primary-500' : 'bg-white/15'}`}>
                    <span className={`absolute top-0.5 left-0.5 w-5 h-5 rounded-full bg-white transition-transform ${
                      s.municipal_opt_in ? 'translate-x-5' : ''}`} />
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
