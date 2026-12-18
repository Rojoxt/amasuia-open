import { Link } from 'react-router-dom'
import { useCallback, useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { MonitorPlay, Radio, VideoOff } from 'lucide-react'
import toast from 'react-hot-toast'

import IntranetNavbar from '../components/IntranetNavbar'
import CameraViewer, { OpenCamera } from '../components/CameraViewer'
import { useLiveFrame } from '../hooks/useLiveFrame'
import { useLiveStream } from '../hooks/useLiveStream'
import Spinner from '../components/Spinner'
import EmptyState from '../components/EmptyState'
import { vigilanciaAPI } from '../services/api'
import { indexLiveHealth, diagnosisMessage } from '../lib/liveHealth'

// Base de polling por cámara — se escala según cámaras visibles
// (el edge mismo escala su captura con el total, así que pollar más
// rápido que eso solo genera 404s y tráfico inútil).
const BASE_REFRESH_MS = 2500

function LiveCard({ cam, edgeOnline, refreshMs, health }) {
  const [streaming, setStreaming] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const dialog = useRef(null)
  const fetchFrame = useCallback(() => vigilanciaAPI.getMyLiveFrame(cam.id), [cam.id])
  const protectedLive = health?.diagnosis === 'e2e_protected'
  const { url, ageS, failed } = useLiveFrame(fetchFrame, refreshMs, !edgeOnline || protectedLive)
  const { canvasRef, live, error } = useLiveStream(cam.id, streaming && !expanded && !protectedLive)

  function open() {
    flushSync(() => setExpanded(true))
    dialog.current.showModal()
    dialog.current.firstElementChild.requestFullscreen?.().catch(() => {})
  }

  if (protectedLive) {
    return (
      <div className="glass rounded-2xl border border-white/10 p-4">
        <p className="font-medium">{cam.name}</p>
        <p className="mt-2 text-sm text-slate-300">{diagnosisMessage(health.diagnosis)}</p>
      </div>
    )
  }

  return (
    <div className="glass rounded-2xl border border-white/10 overflow-hidden">
      <div className="aspect-video bg-slate-950 flex items-center justify-center relative">
        {streaming ? (
          <>
            <canvas ref={canvasRef} className="w-full h-full object-cover" />
            {!live && url && (
              <img src={url} alt={`Última captura de ${cam.name}`} className="absolute inset-0 h-full w-full object-cover" />
            )}
            {!live && (
              <p role="status" className="absolute inset-x-0 bottom-0 bg-slate-950/90 py-1 pl-2 pr-12 text-xs text-slate-200">
                {url && 'Última captura · '}
                {error || 'Esperando imágenes de la cámara…'}
              </p>
            )}
          </>
        ) : url ? (
          <img src={url} alt={cam.name} className="w-full h-full object-cover" />
        ) : (
          <p className="text-sm text-gray-500">
            {failed ? diagnosisMessage(health?.diagnosis) : <Spinner inline size="xs" />}
          </p>
        )}
        {live && (
          <span className="absolute top-2 right-2 flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-red-500/80 text-white">
            <Radio className="w-3 h-3" /> EN VIVO
          </span>
        )}
        <OpenCamera name={cam.name} onClick={open} />
      </div>
      {expanded && <CameraViewer camera={cam} preview={url} dialogRef={dialog} onClose={() => setExpanded(false)} />}
      <div className="p-4 flex items-center justify-between">
        <span className="font-medium">{cam.name}</span>
        <div className="flex items-center gap-2">
          {streaming && (
            <button
              onClick={() => setStreaming(false)}
              className="text-xs px-2 py-1 rounded bg-white/10 hover:bg-white/20"
            >
              Volver a frames
            </button>
          )}
          {!streaming && (
            <button
              onClick={() => setStreaming(true)}
              className="text-xs px-2 py-1 rounded bg-primary-500/30 hover:bg-primary-500/50 text-primary-200"
            >
              Stream continuo
            </button>
          )}
          {!streaming && url && (
            <span className="text-xs px-2 py-0.5 rounded-full bg-white/10 text-slate-200">
              {ageS == null || ageS < 0 ? 'Última captura' : ageS < 15 ? `Captura · hace ${ageS}s` : 'Captura desactualizada'}
            </span>
          )}
        </div>
      </div>
    </div>
  )
}


// Host del XVR/dispositivo — las cámaras del piloto se llaman
// "generic_rtsp 192.168.18.30 ch5"; si hay rtsp_url se prefiere.
function hostOf(cam) {
  const src = cam.rtsp_url || cam.name || ''
  const m = src.match(/(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})/)
  return m ? m[1] : 'sin-host'
}

function groupByHost(cameras) {
  const groups = new Map()
  for (const c of cameras) {
    const h = hostOf(c)
    if (!groups.has(h)) groups.set(h, [])
    groups.get(h).push(c)
  }
  // orden: más cámaras primero, "sin-host" al final
  return [...groups.entries()].sort(([a, ca], [b, cb]) => {
    if (a === 'sin-host') return 1
    if (b === 'sin-host') return -1
    return cb.length - ca.length
  })
}

function XvrGroup({ host, cams, edgeOnline, defaultOpen, health }) {
  const [open, setOpen] = useState(defaultOpen)
  // Polling escalado: con n visibles, cada tile refresca como muy rápido
  // cada n×400ms — el total queda acotado (~2.5 req/s) sin importar el grupo.
  const refreshMs = Math.max(BASE_REFRESH_MS, cams.length * 400)
  const hostState = health?.byHost.get(host)
  return (
    <section className="rounded-2xl border border-white/10 overflow-hidden">
      <button
        onClick={() => setOpen(!open)}
        className="flex w-full items-center justify-between px-4 py-3 bg-white/5 hover:bg-white/10 transition-colors text-left"
      >
        <div className="flex items-center gap-3">
          <span className="font-mono font-semibold">{host === 'sin-host' ? 'Otras cámaras' : host}</span>
          <span className="text-xs text-gray-400">
            {cams.length} {cams.length === 1 ? 'cámara' : 'cámaras'}
          </span>
          {hostState === 'flapping' && (
            <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300">
              Grabador inestable — reconectando
            </span>
          )}
        </div>
        <span className={`text-gray-400 text-sm transition-transform inline-block ${open ? 'rotate-90' : ''}`}>▶</span>
      </button>
      {open && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 p-4">
          {cams.map(c => (
            <LiveCard key={c.id} cam={c} edgeOnline={edgeOnline} refreshMs={refreshMs} health={health?.byCam.get(c.id)} />
          ))}
        </div>
      )}
    </section>
  )
}

export default function EnVivo() {
  const [cameras, setCameras] = useState([])
  const [agents, setAgents] = useState([])
  const [health, setHealth] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    function load() {
      Promise.all([
        vigilanciaAPI.getMyCameras(),
        vigilanciaAPI.getMyAgents().catch(() => ({ data: [] })),
        // Diagnóstico por cámara (issue #207) — opcional: si el API es
        // viejo y no tiene el endpoint, la página cae al mensaje genérico.
        vigilanciaAPI.getLiveHealth().catch(() => null),
      ])
        .then(([cams, ags, lh]) => {
          setCameras(cams.data.filter(c => c.status === 'active'))
          setAgents(ags.data)
          if (lh) setHealth(indexLiveHealth(lh.data))
        })
        .catch(() => toast.error('No se pudieron cargar tus cámaras'))
        .finally(() => setLoading(false))
    }
    load()
    // Re-sondeo ligero: si el edge vuelve, la página se desbloquea sola
    // sin recargar (1 req/30s vs. los ~46 req/30s de la grilla muerta).
    const t = setInterval(load, 30000)
    return () => clearInterval(t)
  }, [])

  // El edge online es precondición de cualquier frame — sin heartbeat
  // reciente, cada tile pedía un 404 garantizado cada 2.5s y el usuario
  // veía N errores sin explicación en vez de UN estado claro de página.
  const edgeOnline = agents.some(
    a => a.last_seen_at && Date.now() - new Date(a.last_seen_at) < 5 * 60000
  )
  const edgeLastSeen = agents
    .map(a => a.last_seen_at)
    .filter(Boolean)
    .sort()
    .at(-1)

  return (
    <div className="min-h-screen bg-linear-to-br from-slate-950 via-slate-900 to-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-5xl mx-auto px-4 pt-32 pb-20">
        <h1 className="text-3xl font-bold mb-2 flex items-center gap-3">
          <MonitorPlay className="w-7 h-7 text-primary-400" /> En vivo
        </h1>
        <p className="text-sm text-gray-400 mb-6">
          Frames cada ~3s o stream continuo bajo demanda — ambos desde tu edge.
        </p>
        {loading ? (
          <Spinner className="py-10" />
        ) : cameras.length === 0 ? (
          <EmptyState
            icon={VideoOff}
            title="Sin cámaras activas"
            hint="Registra una cámara en Mi cuenta para ver sus frames aquí."
            action={
              <Link to="/mi-cuenta"
                className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-sm font-semibold hover:shadow-lg transition">
                Ir a Mi cuenta
              </Link>
            }
          />
        ) : !edgeOnline ? (
          <EmptyState
            icon={VideoOff}
            title="Tu edge está desconectado"
            hint={
              edgeLastSeen
                ? 'Sin señal de tu equipo desde hace un tiempo — ninguna cámara puede mostrar video. Abre AmasuIA Edge en el equipo donde está instalado; esta página se reactiva sola cuando vuelva.'
                : 'Aún no conectas ningún equipo — registra uno desde Mi cuenta para ver tus cámaras aquí.'
            }
            action={
              <Link to="/mi-cuenta"
                className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-sm font-semibold hover:shadow-lg transition">
                Revisar Mi cuenta
              </Link>
            }
          />
        ) : (
          <div className="space-y-4">
            {groupByHost(cameras).map(([host, cams], i) => (
              <XvrGroup key={host} host={host} cams={cams} edgeOnline={edgeOnline} defaultOpen={i === 0} health={health} />
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
