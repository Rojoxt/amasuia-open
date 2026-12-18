import { useState, useEffect, useCallback } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import {
  AlertTriangle, Camera, RefreshCw,
  MapPin, Activity, Bell, Filter, Search, Layers, Volume2, VolumeX
} from 'lucide-react'
import toast from 'react-hot-toast'
import Map from '../components/Map'
import IncidentList from '../components/IncidentList'
import StatsPanel from '../components/StatsPanel'
import EdgeHealth from '../components/EdgeHealth'
import AlertsPanel from '../components/AlertsPanel'
import VerifyQueue from '../components/VerifyQueue'
import LiveCameras from '../components/LiveCameras'
import TrackingPanel from '../components/TrackingPanel'
import TrendsPanel from '../components/TrendsPanel'
import IntranetNavbar from '../components/IntranetNavbar'
import Skeleton from '../components/Skeleton'
import useStore from '../store/useStore'
import { vigilanciaAPI, waitForSession } from '../services/api'
import { useRealtime } from '../hooks/useRealtime'
import { playIncidentAlert } from '../lib/opsSound'
import { districtLabel, refreshCountdownSeconds, scopeZeroCause } from '../lib/dashboard'
import { getMapStyle, setMapStyle } from '../lib/mapStyle'

const SEVERITIES = [
  { v: 'critical', label: 'Crítica' },
  { v: 'high', label: 'Alta' },
  { v: 'med', label: 'Media' },
  { v: 'low', label: 'Baja' },
]

const ZERO_COPY = {
  'no-jurisdiction': {
    title: 'Sin jurisdicción asignada',
    body: 'Tu cuenta policial no tiene distritos asignados. Un administrador de plataforma debe otorgar tu jurisdicción para que este panel reciba incidentes y cámaras.',
  },
  'no-federated-sites': {
    title: 'Sin sitios federados visibles',
    body: 'En tu jurisdicción aún no hay sitios con consentimiento municipal activo. El propietario lo activa desde Configuración → Compartir con autoridades.',
  },
  'no-cameras': {
    title: 'Sin cámaras registradas en sitios federados',
    body: 'Los sitios visibles de tu jurisdicción todavía no tienen cámaras operativas registradas.',
  },
  'cameras-offline': {
    title: 'Cámaras federadas fuera de línea',
    body: 'Hay cámaras visibles en tu jurisdicción, pero ninguna está activa ahora. Si esperabas cámaras de otro distrito, verifica la jurisdicción asignada; si es correcta, revisa Flota para diagnosticar el edge.',
  },
}

export default function Dashboard() {
  const navigate = useNavigate()
  const {
    token,
    incidents,
    setIncidents,
    setCameras,
    setTrackingSessions,
    setActiveIncident,
    setMapCenter,
    setMapZoom,
    wsConnected
  } = useStore()

  const [stats, setStats] = useState(null)
  const [scopeDetails, setScopeDetails] = useState(null)
  const [facets, setFacets] = useState(null)
  const [loading, setLoading] = useState(true)
  const [showFilters, setShowFilters] = useState(false)
  const [filters, setFilters] = useState({ severity: '', kind: '', district: '', q: '' })
  const [groupByDistrict, setGroupByDistrict] = useState(false)
  const [showAlerts, setShowAlerts] = useState(true)
  const [sideTab, setSideTab] = useState('alerts')
  const [lastRefreshAt, setLastRefreshAt] = useState(null)
  const [mapMode, setMapModeState] = useState(() => getMapStyle('dashboard'))
  const handleMapMode = (m) => {
    setMapStyle('dashboard', m)
    setMapModeState(m)
  }
  const [nowTick, setNowTick] = useState(Date.now())
  const [muted, setMuted] = useState(() => localStorage.getItem('opsMuted') === '1')
  const [flash, setFlash] = useState(null) // severidad del último incidente nuevo — flash visual

  // Check authentication — espera el bootstrap: el access token vive
  // solo en memoria y bootstrapSession() lo hidrata desde la cookie
  // amasuia_rt. Sin la espera, un F5 navegaba a /login antes de que
  // llegara el token (la sesión seguía viva pero ya habías salido).
  useEffect(() => {
    if (token) return
    let active = true
    waitForSession().then(() => {
      if (!active || useStore.getState().token) return
      navigate('/login', { replace: true })
    })
    return () => { active = false }
  }, [token, navigate])

  const loadData = useCallback(async (showLoading = true, f = filters) => {
    if (showLoading) setLoading(true)
    try {
      const params = {}
      if (f.severity) params.severity = f.severity
      if (f.kind) params.kind = f.kind
      if (f.district) params.district = f.district
      if (f.q.trim()) params.q = f.q.trim()

      const [incidentsRes, camerasRes, statsRes, facetsRes, scopeRes] = await Promise.all([
        vigilanciaAPI.getActiveIncidents(params),
        // offline incluido: una cámara caída es información operativa,
        // no "inexistente" — se dibuja gris en el mapa.
        vigilanciaAPI.getCameras({ status: 'active,following,offline' }),
        vigilanciaAPI.getDashboardStats(),
        vigilanciaAPI.getIncidentFacets(),
        vigilanciaAPI.getMyScope().catch(() => ({ data: null })),
      ])

      setIncidents(incidentsRes.data)
      setCameras(camerasRes.data)
      setStats(statsRes.data)
      setFacets(facetsRes.data)
      setScopeDetails(scopeRes.data)

      // Sesiones de tracking: incidentes en estado 'tracking' + cola
      // activa global (cubre sesiones cuyo incidente quedó fuera del
      // filtro actual). La respuesta es {incident_id, sessions[]} —
      // se aplana para Map/TrackingPanel.
      const trackedIds = new Set(
        incidentsRes.data.filter(i => i.status === 'tracking').map(i => i.id))
      const activeTrk = await vigilanciaAPI.getActiveTracking().catch(() => ({ data: [] }))
      ;(activeTrk.data || []).forEach(s => trackedIds.add(s.incident_id))
      const trackingResults = await Promise.all(
        [...trackedIds].map(i => vigilanciaAPI.getIncidentTracking(i).catch(() => null)))
      setTrackingSessions(
        trackingResults.filter(Boolean).flatMap(r => r.data.sessions || []))
      setLastRefreshAt(Date.now())
    } catch (error) {
      // fallo de red — el indicador LIVE/OFF del header refleja el estado
      if (showLoading) toast.error('Error cargando datos')
    } finally {
      if (showLoading) setLoading(false)
    }
  }, [filters, setIncidents, setCameras, setStats, setTrackingSessions])

  // Load initial data
  useEffect(() => {
    loadData()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Realtime: WS /vigilancia/realtime/ — severity-aware (spec POLICIA-INTERFAZ
  // §3.1): incident.new critical/high suena y flasha; escalated blip;
  // resolved solo refresca. Siempre termina en reload silencioso de datos.
  useRealtime((payload) => {
    if (payload?.type === 'incident.new' || payload?.type === 'incident.escalated') {
      if (!muted) playIncidentAlert(payload.severity, payload.type)
      if (payload.type === 'incident.new') {
        setFlash(payload.severity)
        setTimeout(() => setFlash(null), 4000)
        const isUrgent = payload.severity === 'critical' || payload.severity === 'high'
        toast(
          (t) => (
            <button
              onClick={() => { navigate(`/incidents/${payload.incident_id}`); toast.dismiss(t.id) }}
              className="text-left"
            >
              <b>{payload.severity === 'critical' ? 'CRÍTICO' : payload.severity === 'high' ? 'Alta' : 'Nuevo'} incidente</b>
              {' '}— toca para atender
            </button>
          ),
          {
            duration: isUrgent ? 10000 : 4000,
            style: isUrgent
              ? { background: payload.severity === 'critical' ? '#7f1d1d' : '#7c2d12', color: '#fff', border: '1px solid rgba(255,255,255,.2)' }
              : undefined,
          }
        )
      }
    }
    loadData(false)
  })

  // Polling cada 5s solo como fallback cuando el WS realtime está caído.
  useEffect(() => {
    if (wsConnected) return
    const interval = setInterval(() => loadData(false), 5000)
    return () => clearInterval(interval)
  }, [wsConnected, loadData])

  useEffect(() => {
    if (wsConnected) return
    setNowTick(Date.now())
    const ticker = setInterval(() => setNowTick(Date.now()), 1000)
    return () => clearInterval(ticker)
  }, [wsConnected])

  const applyFilter = (patch) => {
    const next = { ...filters, ...patch }
    setFilters(next)
    loadData(false, next)
  }

  const handleIncidentClick = (incident) => {
    setActiveIncident(incident)
    if (incident.location?.coordinates) {
      setMapCenter([incident.location.coordinates[1], incident.location.coordinates[0]])
      setMapZoom(16)
    }
  }

  const hasFilters = filters.severity || filters.kind || filters.district || filters.q.trim()
  const zeroCause = scopeZeroCause(stats)
  const jurisdiction = districtLabel(scopeDetails?.districts)
  const refreshIn = refreshCountdownSeconds(lastRefreshAt, nowTick, 5000)

  if (loading) {
    // Skeleton que replica el layout real (header + sidebar + mapa +
    // panel derecho) — mejor que un spinner: el usuario ve la forma
    // de la página mientras cargan los datos.
    return (
      <div className="min-h-dvh xl:h-dvh flex flex-col bg-canvas">
        <IntranetNavbar />
        <div className="pt-[72px] flex-1 flex flex-col min-h-0">
          <div className="border-b border-white/10 px-3 py-2 flex items-center justify-between">
            <Skeleton className="h-6 w-48" />
            <div className="flex items-center gap-2">
              <Skeleton className="h-7 w-16 rounded-lg" />
              <Skeleton className="h-7 w-7 rounded-lg" />
            </div>
          </div>
          <div className="flex-1 flex flex-col xl:flex-row overflow-hidden">
          <aside className="w-full xl:w-96 border-r border-white/10 p-4 space-y-3">
            <Skeleton className="h-6 w-40" />
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-16 w-full" />
            ))}
          </aside>
          <main className="flex-1 bg-slate-900/40 relative">
            <Skeleton className="absolute inset-0 rounded-none" />
            <div className="absolute bottom-4 left-4 right-14 flex gap-2">
              <Skeleton className="h-24 w-64" />
              <Skeleton className="h-24 flex-1 max-w-xl" />
            </div>
          </main>
          <aside className="w-full xl:w-80 border-l border-white/10 p-4 space-y-3">
            <Skeleton className="h-8 w-full" />
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-14 w-full" />
            ))}
          </aside>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-dvh xl:h-dvh flex flex-col bg-canvas text-white">
      <IntranetNavbar />
      <div className="pt-[72px] flex-1 flex flex-col min-h-0">
      {/* Barra operativa — stats y controles del panel, bajo el nav
          compartido de la intranet (mismo kit visual). */}
      <div className="bg-canvas border-b border-white/10 z-10">
        <div className="px-3 py-2 flex flex-wrap gap-2 items-center justify-between">
          <div className="flex items-center gap-4 sm:gap-5 min-w-0">
            <span className="text-[10px] text-gray-500 uppercase tracking-wide hidden md:inline">Panel policial</span>
            {/* Quick Stats */}
            <div className="flex items-center gap-3 sm:gap-5">
              <div className="flex items-center space-x-2">
                <AlertTriangle className="w-4 h-4 text-red-400" />
                <span className="text-sm text-gray-300">
                  <span className="font-bold text-white">{stats?.active_incidents || 0}</span> Activos
                </span>
              </div>
              <div className="flex items-center space-x-2">
                <Camera className="w-4 h-4 text-accent-400" />
                <span className="text-sm text-gray-300">
                  <span className="font-bold text-white">{stats?.active_cameras || 0}</span> Cámaras
                </span>
              </div>
              <div className="flex items-center space-x-2">
                <Activity className="w-4 h-4 text-green-400" />
                <span className="text-sm text-gray-300">
                  <span className="font-bold text-white">{stats?.tracking_sessions || 0}</span> Rastreo
                </span>
              </div>
            </div>
          </div>

          <div className="flex items-center space-x-2">
            {/* Mute alertas sonoras — persiste en localStorage */}
            <button
              onClick={() => setMuted((m) => { localStorage.setItem('opsMuted', m ? '0' : '1'); return !m })}
              className="p-2 rounded-lg transition border bg-white/5 border-white/10 text-gray-300 hover:bg-white/10"
              title={muted ? 'Alertas sonoras OFF' : 'Alertas sonoras ON'}
            >
              {muted ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
            </button>

            <button
              onClick={() => loadData(false)}
              className={`flex items-center gap-1.5 px-2 py-1 rounded-lg transition border ${
                wsConnected
                  ? 'bg-green-500/15 border-green-500/30 text-green-300'
                  : 'bg-amber-500/15 border-amber-500/30 text-amber-200'
              }`}
              title={wsConnected ? 'Realtime conectado — click para actualizar ahora' : `Realtime caído — próximo refresh en ${refreshIn}s; click para actualizar ahora`}
            >
              <span className={`w-2 h-2 rounded-full ${wsConnected ? 'bg-green-400' : 'bg-amber-300'}`} />
              <span className="text-xs font-medium">{wsConnected ? 'LIVE' : `${refreshIn}s`}</span>
              <RefreshCw className="w-3.5 h-3.5" />
            </button>

            {/* Panel lateral toggle */}
            <button
              onClick={() => setShowAlerts(!showAlerts)}
              className="p-2 bg-white/5 border border-white/10 hover:bg-white/10 rounded-lg transition relative"
              title={showAlerts ? 'Ocultar panel' : 'Mostrar panel'}
            >
              <Bell className="w-4 h-4" />
              {stats?.active_incidents > 0 && (
                <span className="absolute -top-1 -right-1 bg-red-500 text-[10px] w-4 h-4 rounded-full flex items-center justify-center font-bold">
                  {stats.active_incidents}
                </span>
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Main Content */}
      <div className="flex-1 flex flex-col xl:flex-row xl:min-h-0 gap-3 p-3 pb-24 xl:pb-3">
        {/* Left Sidebar - Incidents List */}
        <aside className={`w-full h-[max(28rem,60dvh)] xl:h-auto xl:w-80 2xl:w-96 shrink-0 bg-slate-900/60 border rounded-xl overflow-hidden flex flex-col transition-colors duration-500 ${
          flash === 'critical' ? 'border-red-500 shadow-[inset_0_0_30px_rgba(239,68,68,0.15)]'
          : flash === 'high' ? 'border-orange-500 shadow-[inset_0_0_30px_rgba(249,115,22,0.12)]'
          : 'border-white/10'
        }`}>
          <div className="p-3 bg-white/5 border-b border-white/10 flex flex-wrap gap-2 items-center justify-between">
            <h2 className="font-bold text-white flex items-center">
              <AlertTriangle className="w-5 h-5 mr-2 text-red-400" />
              Incidentes Activos
              {hasFilters && (
                <span className="ml-2 text-[10px] px-2 py-0.5 rounded-full bg-primary-500/20 text-primary-300 border border-primary-500/30">
                  filtrado
                </span>
              )}
            </h2>
            <div className="flex items-center gap-1">
              <button
                onClick={() => setGroupByDistrict(g => !g)}
                className={`p-2 rounded-lg transition ${groupByDistrict ? 'bg-primary-500/20 text-primary-300' : 'hover:bg-white/10 text-gray-400'}`}
                title="Agrupar por distrito"
              >
                <Layers className="w-4 h-4" />
              </button>
              <button
                onClick={() => setShowFilters(!showFilters)}
                className={`p-2 rounded-lg transition ${showFilters || hasFilters ? 'bg-primary-500/20 text-primary-300' : 'hover:bg-white/10 text-gray-400'}`}
              >
                <Filter className="w-4 h-4" />
              </button>
            </div>
          </div>

          {showFilters && (
            <div className="p-3 bg-accent-500/5 border-b border-white/10 space-y-2.5">
              {/* Buscador: nombre de sitio */}
              <div className="relative">
                <Search className="absolute left-2.5 top-2 w-4 h-4 text-gray-500" />
                <input
                  value={filters.q}
                  onChange={(e) => applyFilter({ q: e.target.value })}
                  placeholder="Buscar por sitio…"
                  className="w-full pl-8 pr-2 py-1.5 text-sm rounded-lg bg-white/5 border border-white/10 text-white placeholder-gray-500 outline-none focusable focus:border-primary-500"
                />
              </div>
              {/* Severidad — chips desde facetas */}
              <div className="flex flex-wrap gap-1.5">
                {SEVERITIES.map(s => {
                  const n = facets?.severities?.find(x => x.severity === s.v)?.count || 0
                  const active = filters.severity === s.v
                  return (
                    <button
                      key={s.v}
                      onClick={() => applyFilter({ severity: active ? '' : s.v })}
                      className={`px-2.5 py-1 rounded-full text-xs font-medium border transition ${
                        active
                          ? 'bg-primary-500/30 text-primary-200 border-primary-500/50'
                          : 'bg-white/5 text-gray-300 border-white/10 hover:bg-white/10'
                      }`}
                    >
                      {s.label}{n ? ` · ${n}` : ''}
                    </button>
                  )
                })}
              </div>
              {/* Distrito — select poblado por facetas */}
              {facets?.districts?.length > 0 && (
                <select
                  value={filters.district}
                  onChange={(e) => applyFilter({ district: e.target.value })}
                  className="w-full text-sm rounded-lg px-2 py-1.5 bg-slate-800 border border-white/10 text-gray-200 outline-none focusable"
                >
                  <option value="">Todos los distritos</option>
                  {facets.districts.map(d => (
                    <option key={d.district_code} value={d.district_code}>
                      {d.district_name || `Distrito ${d.district_code}`} ({d.count})
                    </option>
                  ))}
                </select>
              )}
              {hasFilters && (
                <button
                  onClick={() => applyFilter({ severity: '', kind: '', district: '', q: '' })}
                  className="text-xs text-primary-300 hover:text-primary-200"
                >
                  Limpiar filtros
                </button>
              )}
            </div>
          )}

          <div className="flex-1 overflow-y-auto custom-scrollbar">
            <IncidentList
              incidents={incidents}
              onIncidentClick={handleIncidentClick}
              groupByDistrict={groupByDistrict}
            />
          </div>
        </aside>

        {/* Center - Map */}
        <main className="relative min-w-0 xl:flex-1 rounded-xl overflow-hidden border border-white/10 bg-slate-900/40">
          <div className="relative z-0 h-[60dvh] min-h-80 xl:h-full xl:min-h-0"><Map onIncidentClick={handleIncidentClick} mode={mapMode} onModeChange={handleMapMode} /></div>

          {/* Map Controls */}
          {mapMode !== 'google' && (
          <div className="absolute top-4 left-4 xl:left-auto xl:right-4 bg-surface border border-white/10 rounded-lg shadow-lg p-2 space-y-2">
            <button
              onClick={() => {
                setMapCenter([-12.046373, -77.042754])
                setMapZoom(13)
              }}
              className="w-10 h-10 flex items-center justify-center hover:bg-white/10 rounded transition"
              title="Centrar mapa en Lima"
            >
              <MapPin className="w-5 h-5 text-gray-300" />
            </button>
          </div>
          )}

          {zeroCause && (
            <div className="m-3 xl:m-0 xl:absolute xl:top-4 xl:left-4 xl:right-24 max-w-sm rounded-xl border border-amber-400/30 bg-slate-950/90 backdrop-blur p-4 shadow-xl">
              <div className="flex items-start gap-3">
                <AlertTriangle className="w-5 h-5 text-amber-300 shrink-0 mt-0.5" />
                <div>
                  <h2 className="font-semibold text-amber-100">{ZERO_COPY[zeroCause].title}</h2>
                  <p className="mt-1 text-sm text-gray-300 leading-relaxed">{ZERO_COPY[zeroCause].body}</p>
                  {jurisdiction && (
                    <p className="mt-2 text-xs text-gray-500">Jurisdicción actual: {jurisdiction}</p>
                  )}
                  {zeroCause === 'cameras-offline' && (
                    <NavLink to="/flota" className="mt-2 inline-flex text-sm font-medium text-primary-300 hover:text-primary-200">
                      Abrir diagnóstico de flota →
                    </NavLink>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* Stats + Edge health overlay — fila compacta, no cubre
              todo el ancho del mapa ni la atribución de Leaflet */}
          <div className="flex flex-wrap gap-2 p-3 xl:absolute xl:bottom-4 xl:left-4 xl:right-14 xl:p-0 xl:items-end pointer-events-none">
            <div className="w-full sm:w-64 pointer-events-auto">
              <EdgeHealth />
            </div>
            <div className="flex-1 basis-72 max-w-xl pointer-events-auto">
              <StatsPanel stats={stats} />
            </div>
          </div>
        </main>

        {/* Right Sidebar - Alertas / Verificación humana */}
        {showAlerts && (
          <aside className="w-full h-[max(28rem,60dvh)] xl:h-auto xl:w-80 2xl:w-96 shrink-0 bg-slate-900/60 border border-white/10 rounded-xl overflow-hidden flex flex-col">
            <div className="flex overflow-x-auto border-b border-white/10 bg-white/5">
              {[['alerts', 'Alertas'], ['verify', 'Verificación'], ['cameras', 'Cámaras'], ['tracking', 'Rastreo'], ['trends', 'Tendencias']].map(([k, label]) => (
                <button
                  key={k}
                  onClick={() => setSideTab(k)}
                  className={`px-3 py-2 text-xs font-medium whitespace-nowrap transition ${
                    sideTab === k
                      ? 'text-primary-300 bg-white/5 border-b-2 border-primary-400'
                      : 'text-gray-400 hover:text-gray-200 border-b-2 border-transparent'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="flex-1 overflow-hidden">
              {sideTab === 'alerts' ? (
                <AlertsPanel />
              ) : sideTab === 'verify' ? (
                <VerifyQueue />
              ) : sideTab === 'tracking' ? (
                <TrackingPanel />
              ) : sideTab === 'trends' ? (
                <TrendsPanel />
              ) : (
                <LiveCameras />
              )}
            </div>
          </aside>
        )}
      </div>
      </div>
    </div>
  )
}
