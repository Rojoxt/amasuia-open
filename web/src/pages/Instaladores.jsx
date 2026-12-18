import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import toast from 'react-hot-toast'
import { Briefcase, MapPin, Wallet, Wrench } from 'lucide-react'
import IntranetNavbar from '../components/IntranetNavbar'
import Spinner from '../components/Spinner'
import EmptyState from '../components/EmptyState'
import { vigilanciaAPI } from '../services/api'
import useStore from '../store/useStore'

const inputCls = 'focusable w-full px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-white placeholder-gray-500 focus:border-primary-500 outline-none'
const cardCls = 'rounded-2xl border border-white/10 bg-white/5 p-5'

// /instaladores — portal del técnico certificado (T24): alta,
// sitios instalados y comisiones residuales por cuenta activa.
export default function Instaladores() {
  // Token do store (não localStorage direto): reage a refresh
  // silencioso e a logout sem reload.
  const token = useStore((s) => s.token)
  const [profile, setProfile] = useState(null)
  const [loaded, setLoaded] = useState(false)
  const [form, setForm] = useState({ business_name: '', phone: '', radius_km: 15, lat: null, lon: null })
  const [installations, setInstallations] = useState([])
  const [commissions, setCommissions] = useState(null)
  const [nearby, setNearby] = useState(null)
  const [busy, setBusy] = useState(false)

  const refresh = useCallback(() => {
    vigilanciaAPI.getMyInstaller()
      .then(r => setProfile(r.data))
      .catch((e) => {
        setProfile(null)
        // 404 = aún no es instalador (muestra el alta) — solo errores
        // reales ameritan toast.
        if (e.response?.status !== 404) toast.error('No se pudo cargar tu perfil de instalador')
      })
      .finally(() => setLoaded(true))
  }, [])

  useEffect(() => { if (token) refresh() }, [token, refresh])

  useEffect(() => {
    if (!profile) return
    vigilanciaAPI.getMyInstallations()
      .then(r => setInstallations(r.data?.items || []))
      .catch(() => toast.error('No se pudieron cargar tus instalaciones'))
    vigilanciaAPI.getMyCommissions()
      .then(r => setCommissions(r.data))
      .catch(() => toast.error('No se pudieron cargar tus comisiones'))
  }, [profile])

  const useMyLocation = () => {
    navigator.geolocation?.getCurrentPosition(
      pos => setForm(f => ({ ...f, lat: pos.coords.latitude, lon: pos.coords.longitude })),
      () => toast.error('No se pudo obtener la ubicación'),
    )
  }

  const register = async e => {
    e.preventDefault()
    setBusy(true)
    try {
      const r = await vigilanciaAPI.registerInstaller({
        business_name: form.business_name,
        phone: form.phone || null,
        lat: form.lat,
        lon: form.lon,
        radius_km: Number(form.radius_km) || 15,
      })
      setProfile(r.data)
      toast.success('Perfil de instalador registrado')
    } catch (err) {
      toast.error(err.response?.data?.detail || 'No se pudo registrar')
    } finally {
      setBusy(false)
    }
  }

  const searchNearby = async () => {
    if (form.lat == null) return toast.error('Marca tu ubicación primero')
    try {
      const r = await vigilanciaAPI.getNearbyInstallers({
        lat: form.lat, lon: form.lon, radius_km: form.radius_km,
      })
      setNearby(r.data)
    } catch {
      toast.error('Búsqueda no disponible')
    }
  }

  const claimSite = async () => {
    const site_id = window.prompt('ID del sitio que instalaste (visible en el portal del cliente):')
    if (!site_id) return
    try {
      await vigilanciaAPI.linkInstallation(Number(site_id))
      toast.success('Instalación vinculada')
      vigilanciaAPI.getMyInstallations().then(r => setInstallations(r.data?.items || []))
      vigilanciaAPI.getMyCommissions().then(r => setCommissions(r.data))
        .catch(() => toast.error('Instalación vinculada, pero no se pudieron cargar las comisiones'))
    } catch (err) {
      toast.error(err.response?.data?.detail || 'No se pudo vincular')
    }
  }

  const fmtSoles = cents => `S/ ${(cents / 100).toFixed(2)}`

  return (
    <div className="min-h-screen bg-linear-to-br from-slate-950 via-slate-900 to-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-4xl mx-auto px-4 pt-32 pb-20">
        <h1 className="text-3xl font-bold mb-2">Portal de instaladores</h1>
        <p className="text-gray-400 text-sm mb-8">
          Registra tu negocio, vincula las cuentas que instalas y acumula
          comisiones residuales por cada sitio activo.
        </p>

        {!token && (
          <div className={cardCls}>
            <p className="text-sm text-gray-300 mb-4">Inicia sesión para acceder al portal.</p>
            <Link to="/login" className="text-primary-400 hover:underline text-sm">Ir a login →</Link>
          </div>
        )}

        {token && !loaded && <Spinner size="sm" className="py-4" />}

        {token && loaded && !profile && (
          <form onSubmit={register} className={`${cardCls} space-y-4`}>
            <h2 className="font-semibold flex items-center gap-2"><Briefcase size={18} /> Alta de instalador</h2>
            <input className={inputCls} placeholder="Nombre del negocio *"
              value={form.business_name}
              onChange={e => setForm(f => ({ ...f, business_name: e.target.value }))} required />
            <input className={inputCls} placeholder="WhatsApp de contacto"
              value={form.phone}
              onChange={e => setForm(f => ({ ...f, phone: e.target.value }))} />
            <div className="flex items-center gap-3">
              <button type="button" onClick={useMyLocation}
                className="px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-xs hover:border-primary-500">
                <MapPin size={14} className="inline mr-1" />Usar mi ubicación
              </button>
              <span className="text-xs text-gray-500">
                {form.lat != null ? `${form.lat.toFixed(4)}, ${form.lon.toFixed(4)}` : 'sin ubicación — opcional'}
              </span>
            </div>
            <label className="block text-xs text-gray-400">
              Radio de servicio (km)
              <input type="number" min="1" max="200" className={`${inputCls} mt-1`}
                value={form.radius_km}
                onChange={e => setForm(f => ({ ...f, radius_km: e.target.value }))} />
            </label>
            <button type="submit" disabled={busy}
              className="px-5 py-2.5 rounded-lg bg-linear-to-r from-primary-500 to-accent-500 text-sm font-semibold disabled:opacity-50">
              {busy ? 'Guardando…' : 'Registrarme como instalador'}
            </button>
          </form>
        )}

        {token && profile && (
          <div className="space-y-6">
            <div className="grid sm:grid-cols-3 gap-4">
              <div className={cardCls}>
                <p className="text-xs text-gray-400">Negocio</p>
                <p className="font-semibold mt-1">{profile.business_name}</p>
                <p className="text-xs text-gray-500 mt-1">radio {profile.service_radius_km} km · {profile.status}</p>
              </div>
              <div className={cardCls}>
                <p className="text-xs text-gray-400 flex items-center gap-1"><Wrench size={12} /> Cuentas instaladas</p>
                <p className="text-2xl font-bold mt-1">{profile.sites_installed ?? installations.length}</p>
              </div>
              <div className={cardCls}>
                <p className="text-xs text-gray-400 flex items-center gap-1"><Wallet size={12} /> Comisiones acumuladas</p>
                <p className="text-2xl font-bold mt-1 text-emerald-400">
                  {commissions ? fmtSoles(commissions.accrued_cents) : '—'}
                </p>
                {commissions && (
                  <p className="text-xs text-gray-500 mt-1">
                    {fmtSoles(commissions.commission_cents_per_site)}/mes por cuenta activa
                  </p>
                )}
              </div>
            </div>

            <div className={cardCls}>
              <div className="flex items-center justify-between mb-3">
                <h2 className="font-semibold">Mis instalaciones</h2>
                <button onClick={claimSite}
                  className="px-3 py-1.5 rounded-lg bg-primary-500/20 border border-primary-500/40 text-xs hover:bg-primary-500/30">
                  + Vincular sitio
                </button>
              </div>
              {installations.length === 0 ? (
                <EmptyState icon={Wrench} title="Aún no vinculaste sitios"
                  hint="Pide el ID del sitio al cliente (visible en su portal) y vincúlalo aquí."
                  className="p-5!" />
              ) : (
                <ul className="space-y-2">
                  {installations.map(i => (
                    <li key={i.id} className="flex items-center justify-between text-sm py-2 border-b border-white/5">
                      <span>{i.site_name} <span className="text-gray-500">({i.site_type})</span></span>
                      <span className={i.active ? 'text-emerald-400 text-xs' : 'text-gray-500 text-xs'}>
                        {i.active ? 'activa' : 'inactiva'}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className={cardCls}>
              <h2 className="font-semibold mb-3">Comisiones</h2>
              {!commissions || commissions.items.length === 0 ? (
                <EmptyState icon={Wallet} title="Sin comisiones registradas"
                  hint="Se acumulan por cada cuenta activa que instalaste, por período."
                  className="p-5!" />
              ) : (
                <ul className="space-y-2">
                  {commissions.items.map(c => (
                    <li key={c.id} className="flex items-center justify-between text-sm py-2 border-b border-white/5">
                      <span>{c.site_name} <span className="text-gray-500">· {c.period}</span></span>
                      <span className={c.status === 'paid' ? 'text-gray-400' : 'text-emerald-400'}>
                        {fmtSoles(c.amount_cents)} {c.status === 'paid' ? '· pagada' : '· acumulada'}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className={cardCls}>
              <h2 className="font-semibold mb-3">Instaladores cercanos</h2>
              <p className="text-xs text-gray-500 mb-3">
                Útil para derivar clientes fuera de tu zona o subcontratar.
              </p>
              <button onClick={searchNearby}
                className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-sm hover:border-primary-500">
                Buscar en mi zona
              </button>
              {nearby && (
                <ul className="mt-4 space-y-2">
                  {nearby.items.length === 0 && <li className="text-sm text-gray-500">Sin resultados.</li>}
                  {nearby.items.map((p, idx) => (
                    <li key={idx} className="text-sm flex justify-between py-1 border-b border-white/5">
                      <span>{p.business_name} {p.covers_point ? '· cubre tu zona' : ''}</span>
                      <span className="text-gray-500">{(p.distance_m / 1000).toFixed(1)} km</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
