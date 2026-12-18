import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ShieldCheck, ShieldX, RefreshCw, CheckCircle2, Camera, Volume2,
  Clock, ChevronRight, ImageOff,
} from 'lucide-react'
import toast from 'react-hot-toast'
import { vigilanciaAPI, API_BASE_URL } from '../services/api'
import useStore from '../store/useStore'
import { isStaffToken } from '../lib/jwt'
import IntranetNavbar from '../components/IntranetNavbar'
import Spinner from '../components/Spinner'
import EmptyState from '../components/EmptyState'

// Cola de verificación humana (R26 — spec POLICIA-INTERFAZ §3.2).
// El edge detecta y los incidentes high/critical se encolan aquí antes
// de escalar: un operador confirma o descarta como falso positivo.
// Diseño "bandeja cero": la decisión objetivo es < 5 segundos por item.

const SEV_LABEL = { low: 'baja', med: 'media', high: 'alta', critical: 'crítica' }
const SEV_CLS = {
  low: 'bg-slate-700 text-slate-200',
  med: 'bg-yellow-500/20 text-yellow-300',
  high: 'bg-orange-500/20 text-orange-300',
  critical: 'bg-red-500/20 text-red-300',
}

// Taxonomía mínima de falso positivo — alimenta la métrica honesta del
// piloto (success_rate) y el filtro del edge. Se envía como prefijo de note.
const FP_REASONS = [
  { key: 'mascota', label: 'Mascota' },
  { key: 'vehiculo_normal', label: 'Vehículo normal' },
  { key: 'sombra_iluminacion', label: 'Sombra / iluminación' },
  { key: 'otro', label: 'Otro' },
]

const fmtTs = (iso) => {
  try {
    return new Date(iso).toLocaleString('es-PE', {
      day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit',
    })
  } catch { return iso }
}

export default function Verificacion() {
  const token = useStore((s) => s.token)
  const isStaff = isStaffToken(token)

  const [queue, setQueue] = useState(null) // null = cargando
  const [current, setCurrent] = useState(0)
  const [cameras, setCameras] = useState({})
  const [imgUrl, setImgUrl] = useState(null)
  const [imgBusy, setImgBusy] = useState(false)
  const [fpReason, setFpReason] = useState(null)
  const [busy, setBusy] = useState(false)
  const [stats, setStats] = useState({ confirmed: 0, rejected: 0 })
  const pollRef = useRef(null)

  const load = useCallback(async (quiet = false) => {
    try {
      const { data } = await vigilanciaAPI.getVerifyQueue({ status: 'pending', limit: 50 })
      setQueue((prev) => {
        // Si el item en curso sigue en la cola nueva, conservar posición
        if (prev && prev.length && data.length) {
          const currentId = prev[current]?.id
          const idx = data.findIndex((it) => it.id === currentId)
          if (idx >= 0) setCurrent(idx)
        }
        return data
      })
    } catch (e) {
      if (!quiet) toast.error(e.response?.data?.detail || 'No se pudo cargar la cola')
      setQueue((q) => q ?? [])
    }
  }, [current])

  useEffect(() => {
    if (!isStaff) return
    load()
    vigilanciaAPI.getCameras().then(({ data }) => {
      const map = {}
      for (const c of data || []) map[c.id] = c
      setCameras(map)
    }).catch(() => {})
    pollRef.current = setInterval(() => load(true), 15000)
    return () => clearInterval(pollRef.current)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isStaff])

  const item = queue?.[current] ?? null

  // Snapshot embebido del item en curso: se emite URL firmada (media-gateway,
  // token opaco — no requiere Authorization, por eso <img> directo funciona)
  useEffect(() => {
    setImgUrl(null)
    setFpReason(null)
    if (!item?.snapshot_key) return
    let cancelled = false
    setImgBusy(true)
    vigilanciaAPI.issueEvidenceUrl(item.event_id, 'snapshot', 900)
      .then(({ data }) => { if (!cancelled) setImgUrl(`${API_BASE_URL}${data.url}`) })
      .catch(() => {})
      .finally(() => { if (!cancelled) setImgBusy(false) })
    return () => { cancelled = true }
  }, [item?.id, item?.event_id, item?.snapshot_key])

  const decide = async (decision) => {
    if (!item || busy) return
    setBusy(true)
    const note = decision === 'rejected' && fpReason
      ? `fp:${fpReason}`
      : undefined
    try {
      await vigilanciaAPI.decideVerifyQueue(item.id, decision, note)
      setStats((s) => ({ ...s, [decision === 'confirmed' ? 'confirmed' : 'rejected']: s[decision === 'confirmed' ? 'confirmed' : 'rejected'] + 1 }))
      toast.success(decision === 'confirmed' ? 'Evento confirmado — escala' : 'Descartado como falso positivo', {
        icon: decision === 'confirmed' ? '✓' : '✗',
        duration: 1500,
      })
      // Avanzar: quitar el item decidido; el siguiente ocupa su posición
      setQueue((q) => {
        const next = q.filter((it) => it.id !== item.id)
        setCurrent((c) => Math.min(c, Math.max(0, next.length - 1)))
        return next
      })
    } catch (e) {
      toast.error(e.response?.data?.detail || 'No se pudo registrar la decisión')
      if (e.response?.status === 404) load(true) // ya decidido por otro operador
    } finally {
      setBusy(false)
    }
  }

  // Atajos de teclado: C confirma, F falso positivo, 1-4 motivo FP, ←/→ navega
  useEffect(() => {
    if (!isStaff) return
    const onKey = (e) => {
      if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return
      const k = e.key.toLowerCase()
      if (k === 'c') decide('confirmed')
      else if (k === 'f') decide('rejected')
      else if (k >= '1' && k <= '4') setFpReason(FP_REASONS[Number(k) - 1]?.key ?? null)
      else if (k === 'arrowright') setCurrent((c) => Math.min(c + 1, (queue?.length ?? 1) - 1))
      else if (k === 'arrowleft') setCurrent((c) => Math.max(c - 1, 0))
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isStaff, item, busy, fpReason, queue])

  if (!isStaff) {
    return (
      <div className="min-h-screen bg-slate-950 text-white">
        <IntranetNavbar />
        <div className="max-w-xl mx-auto pt-32 p-4">
          <EmptyState
            icon={ShieldX}
            title="Acceso staff"
            hint="La cola de verificación es exclusiva de operadores y efectivos verificados."
          />
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-5xl mx-auto pt-24 p-4 space-y-4">
        <div className="flex items-center justify-between flex-wrap gap-3">
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <ShieldCheck className="w-7 h-7 text-primary-400" />
            Verificación humana
            {queue?.length > 0 && (
              <span className="ml-2 px-2.5 py-0.5 rounded-full bg-red-500/20 text-red-300 text-sm font-semibold">
                {queue.length} pendiente{queue.length !== 1 ? 's' : ''}
              </span>
            )}
          </h1>
          <div className="flex items-center gap-3 text-sm text-slate-400">
            {(stats.confirmed + stats.rejected) > 0 && (
              <span>
                turno: <b className="text-green-400">{stats.confirmed}✓</b>{' '}
                <b className="text-red-400">{stats.rejected}✗</b>
              </span>
            )}
            <button
              onClick={() => load()}
              className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 transition-colors"
              title="Actualizar cola"
            >
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>
        </div>

        {queue === null ? (
          <div className="flex justify-center py-24"><Spinner /></div>
        ) : queue.length === 0 ? (
          <div className="pt-12">
            <EmptyState
              icon={CheckCircle2}
              title="Bandeja cero"
              hint="No hay eventos pendientes de verificación. La cola se actualiza sola cada 15 segundos."
            />
          </div>
        ) : (
          <div className="grid md:grid-cols-[1fr_260px] gap-4">
            {/* Item en curso */}
            <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden">
              <div className="relative aspect-video bg-slate-950 flex items-center justify-center">
                {item.snapshot_key ? (
                  imgUrl ? (
                    <img src={imgUrl} alt="snapshot del evento" className="w-full h-full object-contain" />
                  ) : (
                    <div className="text-slate-500 text-sm">{imgBusy ? 'cargando imagen…' : 'imagen no disponible'}</div>
                  )
                ) : (
                  <div className="flex flex-col items-center text-slate-600 gap-2">
                    <ImageOff className="w-10 h-10" />
                    <span className="text-sm">evento sin snapshot — decide por metadata</span>
                  </div>
                )}
                <span className={`absolute top-3 left-3 px-2.5 py-1 rounded-full text-xs font-semibold ${SEV_CLS[item.severity] || SEV_CLS.med}`}>
                  {SEV_LABEL[item.severity] || item.severity}
                </span>
                <span className="absolute top-3 right-3 px-2.5 py-1 rounded-full bg-slate-800/80 text-xs text-slate-300">
                  {current + 1} / {queue.length}
                </span>
              </div>

              <div className="p-4 space-y-3">
                <div className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-slate-300">
                  <span className="flex items-center gap-1.5">
                    <Clock className="w-4 h-4 text-slate-500" /> {fmtTs(item.ts)}
                  </span>
                  <span className="flex items-center gap-1.5">
                    <Camera className="w-4 h-4 text-slate-500" />
                    {cameras[item.camera_id]?.name || `cámara #${item.camera_id}`}
                  </span>
                  <span className="text-slate-500">fuente: {item.source}</span>
                </div>

                {item.objects?.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {item.objects.map((o, i) => (
                      <span key={i} className="px-2 py-1 rounded-md bg-slate-800 text-xs text-slate-200">
                        {o.class}{typeof o.score === 'number' ? ` ${(o.score * 100).toFixed(0)}%` : ''}
                      </span>
                    ))}
                  </div>
                )}
                {item.audio_hits?.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {item.audio_hits.map((a, i) => (
                      <span key={i} className="px-2 py-1 rounded-md bg-accent-500/15 text-accent-300 text-xs flex items-center gap-1">
                        <Volume2 className="w-3 h-3" /> {a.class}
                      </span>
                    ))}
                  </div>
                )}

                {/* Motivos de falso positivo (opcional, mejora la métrica) */}
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <span className="text-xs text-slate-500">motivo FP:</span>
                  {FP_REASONS.map((r, i) => (
                    <button
                      key={r.key}
                      onClick={() => setFpReason((cur) => (cur === r.key ? null : r.key))}
                      className={`px-2.5 py-1 rounded-md text-xs transition-colors ${
                        fpReason === r.key
                          ? 'bg-red-500/30 text-red-200 ring-1 ring-red-500/50'
                          : 'bg-slate-800 text-slate-400 hover:bg-slate-700'
                      }`}
                      title={`tecla ${i + 1}`}
                    >
                      {r.label}
                    </button>
                  ))}
                </div>

                <div className="grid grid-cols-2 gap-3 pt-2">
                  <button
                    onClick={() => decide('rejected')}
                    disabled={busy}
                    className="py-3 rounded-xl bg-red-500/15 hover:bg-red-500/25 text-red-300 font-semibold transition-colors disabled:opacity-50 flex items-center justify-center gap-2"
                  >
                    <ShieldX className="w-5 h-5" />
                    Falso positivo
                    <kbd className="ml-1 px-1.5 py-0.5 rounded bg-slate-800 text-[10px] text-slate-400">F</kbd>
                  </button>
                  <button
                    onClick={() => decide('confirmed')}
                    disabled={busy}
                    className="py-3 rounded-xl bg-green-500/15 hover:bg-green-500/25 text-green-300 font-semibold transition-colors disabled:opacity-50 flex items-center justify-center gap-2"
                  >
                    <ShieldCheck className="w-5 h-5" />
                    Confirmar
                    <kbd className="ml-1 px-1.5 py-0.5 rounded bg-slate-800 text-[10px] text-slate-400">C</kbd>
                  </button>
                </div>
              </div>
            </div>

            {/* Cola siguiente */}
            <div className="space-y-2">
              <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wide">a continuación</h2>
              <div className="space-y-1.5 max-h-[60vh] overflow-y-auto pr-1">
                {queue.map((it, i) => (
                  <button
                    key={it.id}
                    onClick={() => setCurrent(i)}
                    className={`w-full text-left px-3 py-2 rounded-lg text-sm flex items-center gap-2 transition-colors ${
                      i === current
                        ? 'bg-primary-500/15 ring-1 ring-primary-500/40 text-white'
                        : 'bg-slate-900 text-slate-400 hover:bg-slate-800'
                    }`}
                  >
                    <span className={`w-2 h-2 rounded-full shrink-0 ${
                      it.severity === 'critical' ? 'bg-red-500' : it.severity === 'high' ? 'bg-orange-400' : 'bg-yellow-500'
                    }`} />
                    <span className="truncate flex-1">{fmtTs(it.ts)}</span>
                    <ChevronRight className="w-3.5 h-3.5 shrink-0 opacity-50" />
                  </button>
                ))}
              </div>
              <p className="text-xs text-slate-600 pt-2">
                ← → navega · C confirma · F descarta · 1-4 motivo FP
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
