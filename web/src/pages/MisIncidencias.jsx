import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle, Share2, Copy, MessageCircle, Flag, X, ChevronRight,
  ChevronLeft, Eye, Play, ImageOff, LayoutGrid, List, Trash2,
} from 'lucide-react'
import toast from 'react-hot-toast'

import IntranetNavbar from '../components/IntranetNavbar'
import { Thumb, MediaModal } from '../components/media'
import Spinner from '../components/Spinner'
import EmptyState from '../components/EmptyState'
import ConfirmDialog from '../components/ConfirmDialog'
import { vigilanciaAPI } from '../services/api'
import { getIncidentTypeLabel, getStatusLabel } from '../lib/utils'
import { reportSuspensionFromError } from '../lib/reportStanding'

const SEVERITY = {
  low: ['Baja', 'bg-gray-500/20 text-gray-300'],
  med: ['Media', 'bg-yellow-500/20 text-yellow-300'],
  high: ['Alta', 'bg-orange-500/20 text-orange-300'],
  critical: ['Crítica', 'bg-red-500/20 text-red-300'],
}

const PAGE_SIZE = 9

// Carrusel de evidencia por incidencia: solo el slide visible descarga
// media — una tarjeta con 4 evidencias hace 1 request, no 4.
function EvidenceCarousel({ incident, onMedia }) {
  const [idx, setIdx] = useState(0)
  const evs = (incident.evidence || []).filter(e => e.has_snapshot || e.has_clip)

  if (evs.length === 0) {
    return (
      <div className="aspect-video w-full rounded-xl bg-white/5 border border-white/10 flex flex-col items-center justify-center text-gray-600 gap-1.5">
        <ImageOff className="w-7 h-7" />
        <span className="text-[11px]">Sin evidencia visual</span>
      </div>
    )
  }

  const ev = evs[idx]
  const extra = Math.max(0, (incident.event_count || 0) - evs.length)

  return (
    <div className="relative aspect-video w-full rounded-xl overflow-hidden border border-white/10 group/car">
      <button
        onClick={() => onMedia({ event: ev, kind: ev.has_clip ? 'clip_web' : 'snapshot' })}
        className="block w-full h-full"
      >
        <Thumb key={ev.id} event={ev} />
        <span className="absolute inset-0 bg-black/0 hover:bg-black/40 transition flex items-center justify-center">
          {ev.has_clip
            ? <Play className="w-6 h-6 text-white opacity-0 group-hover/car:opacity-100 transition" />
            : <Eye className="w-6 h-6 text-white opacity-0 group-hover/car:opacity-100 transition" />}
        </span>
      </button>

      {evs.length > 1 && (
        <>
          <button
            onClick={() => setIdx(v => (v - 1 + evs.length) % evs.length)}
            className="absolute left-1.5 top-1/2 -translate-y-1/2 bg-black/60 hover:bg-black/80 rounded-full p-1 transition"
            aria-label="Anterior"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <button
            onClick={() => setIdx(v => (v + 1) % evs.length)}
            className="absolute right-1.5 top-1/2 -translate-y-1/2 bg-black/60 hover:bg-black/80 rounded-full p-1 transition"
            aria-label="Siguiente"
          >
            <ChevronRight className="w-4 h-4" />
          </button>
          <span className="absolute bottom-1.5 right-1.5 bg-black/60 rounded-full px-2 py-0.5 text-[10px] text-gray-200">
            {idx + 1}/{evs.length}{extra > 0 ? ` (+${extra})` : ''}
          </span>
        </>
      )}
      {evs.length === 1 && extra > 0 && (
        <Link to={`/mis-incidencias/${incident.id}`}
          className="absolute bottom-1.5 right-1.5 bg-black/60 hover:bg-black/80 rounded-full px-2 py-0.5 text-[10px] text-gray-200 transition">
          +{extra} más
        </Link>
      )}
    </div>
  )
}

function IncidentMeta({ i }) {
  return (
    <>
      <div className="flex items-center gap-2 flex-wrap">
        <span className="font-semibold group-hover:text-primary-300 transition">
          #{i.id} — {getIncidentTypeLabel(i.kind)}
        </span>
        <span className={`text-xs px-2 py-0.5 rounded-full ${(SEVERITY[i.severity] || SEVERITY.low)[1]}`}>
          {(SEVERITY[i.severity] || SEVERITY.low)[0]}
        </span>
        <span className="text-xs text-gray-500">{getStatusLabel(i.status)}</span>
      </div>
      <p className="text-sm text-gray-400 mt-1 truncate">
        {i.description || '—'} · {new Date(i.opened_at).toLocaleString('es-PE')}
        {i.event_count > 0 && ` · ${i.event_count} evento${i.event_count !== 1 ? 's' : ''}`}
      </p>
    </>
  )
}

export default function MisIncidencias() {
  const [incidents, setIncidents] = useState([])
  const [loading, setLoading] = useState(true)
  const [view, setView] = useState('grid') // 'grid' | 'compact'
  const [page, setPage] = useState(0)
  const [share, setShare] = useState(null) // {incident_id, links, whatsapp}
  const [media, setMedia] = useState(null) // {event, kind}
  const [showReport, setShowReport] = useState(false)
  const [reportText, setReportText] = useState('')
  const [sending, setSending] = useState(false)
  const [reportReceipt, setReportReceipt] = useState(null)
  const [verifyReportPhone, setVerifyReportPhone] = useState(false)
  const [reportSuspension, setReportSuspension] = useState(null)
  const [confirmDel, setConfirmDel] = useState(null) // id del incidente a eliminar
  const [deleting, setDeleting] = useState(false)

  useEffect(() => {
    vigilanciaAPI.getMyIncidents()
      .then(r => setIncidents(r.data))
      .catch(() => toast.error('No se pudieron cargar las incidencias'))
      .finally(() => setLoading(false))
  }, [])

  const totalPages = Math.max(1, Math.ceil(incidents.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages - 1)
  const pageItems = incidents.slice(safePage * PAGE_SIZE, safePage * PAGE_SIZE + PAGE_SIZE)

  const goToPage = (p) => {
    setPage(p)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const handleShare = async (id) => {
    try {
      const { data } = await vigilanciaAPI.shareIncident(id)
      setShare(data)
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Sin evidencia para compartir')
    }
  }

  const handleDelete = (id) => setConfirmDel(id)

  const confirmDelete = async () => {
    const id = confirmDel
    setDeleting(true)
    try {
      await vigilanciaAPI.deleteIncident(id)
      toast.success(`Incidente #${id} eliminado`)
      setIncidents(list => list.filter(i => i.id !== id))
      setConfirmDel(null)
    } catch {
      toast.error('No se pudo eliminar')
    } finally {
      setDeleting(false)
    }
  }

  const handleReport = async (e) => {
    e.preventDefault()
    setSending(true)
    setVerifyReportPhone(false)
    setReportSuspension(null)
    try {
      const { data } = await vigilanciaAPI.reportSuspicion({ description: reportText })
      setReportReceipt(data.incident_id)
      setShowReport(false)
      setReportText('')
      vigilanciaAPI.getMyIncidents()
        .then(r => setIncidents(r.data))
        .catch(() => toast.error('No se pudo actualizar la lista de incidencias'))
    } catch (err) {
      const detail = err.response?.data?.detail
      const suspension = reportSuspensionFromError(err)
      if (suspension) {
        setReportSuspension(suspension)
      } else if (err.response?.status === 403 && detail === 'verifica tu teléfono antes de reportar') {
        setVerifyReportPhone(true)
      } else {
        toast.error(typeof detail === 'string' ? detail : 'No se pudo reportar')
      }
    } finally {
      setSending(false)
    }
  }

  const copy = (url) => {
    navigator.clipboard.writeText(url)
    toast.success('Enlace copiado')
  }

  return (
    <div className="min-h-screen bg-linear-to-br from-slate-950 via-slate-900 to-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-6xl mx-auto px-4 pt-32 pb-20">
        {reportReceipt && (
          <p role="status" className="mb-4 text-sm text-gray-200">
            Reporte registrado.{' '}
            <Link to={`/mis-incidencias/${reportReceipt}`} className="text-primary-300 underline">
              Abrir incidencia #{reportReceipt}
            </Link>
          </p>
        )}
        <div className="flex items-center justify-between mb-6 flex-wrap gap-3">
          <h1 className="text-2xl font-bold flex items-center gap-3">
            <AlertTriangle className="w-6 h-6 text-primary-400" /> Incidencias
          </h1>
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex rounded-full bg-white/5 border border-white/10 p-0.5">
              <button
                onClick={() => setView('grid')}
                className={`p-2 rounded-full transition ${view === 'grid' ? 'bg-primary-500/30 text-primary-300' : 'text-gray-500 hover:text-gray-300'}`}
                title="Vista cuadrícula"
              >
                <LayoutGrid className="w-4 h-4" />
              </button>
              <button
                onClick={() => setView('compact')}
                className={`p-2 rounded-full transition ${view === 'compact' ? 'bg-primary-500/30 text-primary-300' : 'text-gray-500 hover:text-gray-300'}`}
                title="Vista compacta (sin fotos — carga instantánea)"
              >
                <List className="w-4 h-4" />
              </button>
            </div>
            <Link to="/mi-evidencia"
              className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-white/5 border border-white/10 text-sm text-gray-300 hover:bg-white/10 transition">
              Gestionar evidencia
            </Link>
            <button
              onClick={() => setShowReport(true)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-sm font-semibold hover:shadow-lg transition"
            >
              <Flag className="w-4 h-4" /> Reportar sospecha
            </button>
          </div>
        </div>
        <p className="text-sm text-gray-400 mb-6">
          Cada detección firma su evidencia en el edge — toca una miniatura para verla completa.
        </p>

        {loading ? (
          <Spinner className="py-10" />
        ) : incidents.length === 0 ? (
          <EmptyState
            icon={AlertTriangle}
            title="Sin incidencias en tu sitio todavía"
            hint="Las detecciones de tus cámaras aparecerán aquí; también puedes reportar algo sospechoso tú mismo."
            action={
              <button type="button" onClick={() => setShowReport(true)}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-sm font-semibold hover:shadow-lg transition">
                <Flag className="w-4 h-4" /> Reportar sospecha
              </button>
            }
          />
        ) : view === 'compact' ? (
          <div className="space-y-2">
            {pageItems.map(i => (
              <div key={i.id} className="glass rounded-xl px-4 py-3 border border-white/10 flex items-center justify-between gap-3">
                <Link to={`/mis-incidencias/${i.id}`} className="min-w-0 flex-1 group">
                  <IncidentMeta i={i} />
                </Link>
                <button
                  onClick={() => handleShare(i.id)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white/5 border border-white/10 text-xs text-primary-300 hover:bg-white/10 transition whitespace-nowrap"
                >
                  <Share2 className="w-3.5 h-3.5" /> Compartir
                </button>
                <button
                  onClick={() => handleDelete(i.id)}
                  title="Eliminar incidente (los eventos y evidencia se conservan)"
                  className="p-1.5 rounded-full text-gray-500 hover:text-red-400 hover:bg-red-500/10 transition shrink-0"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
                <Link to={`/mis-incidencias/${i.id}`} className="text-gray-500 hover:text-white shrink-0">
                  <ChevronRight className="w-5 h-5" />
                </Link>
              </div>
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {pageItems.map(i => (
              <div key={i.id} className="glass rounded-2xl p-4 border border-white/10 flex flex-col">
                <Link to={`/mis-incidencias/${i.id}`} className="group mb-3">
                  <IncidentMeta i={i} />
                </Link>
                <EvidenceCarousel incident={i} onMedia={setMedia} />
                <div className="mt-3 flex items-center justify-between">
                  <Link to={`/mis-incidencias/${i.id}`}
                    className="text-xs text-gray-400 hover:text-white transition inline-flex items-center gap-1">
                    Detalle <ChevronRight className="w-3.5 h-3.5" />
                  </Link>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      onClick={() => handleShare(i.id)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white/5 border border-white/10 text-xs text-primary-300 hover:bg-white/10 transition"
                    >
                      <Share2 className="w-3.5 h-3.5" /> Compartir
                    </button>
                    <button
                      onClick={() => handleDelete(i.id)}
                      title="Eliminar incidente (los eventos y evidencia se conservan)"
                      className="p-1.5 rounded-full text-gray-500 hover:text-red-400 hover:bg-red-500/10 transition"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Paginación */}
        {!loading && totalPages > 1 && (
          <div className="mt-8 flex items-center justify-center gap-2">
            <button
              onClick={() => goToPage(safePage - 1)}
              disabled={safePage === 0}
              className="p-2 rounded-full bg-white/5 border border-white/10 text-gray-300 hover:bg-white/10 transition disabled:opacity-30"
              aria-label="Página anterior"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            {Array.from({ length: totalPages }, (_, p) => (
              <button
                key={p}
                onClick={() => goToPage(p)}
                className={`w-9 h-9 rounded-full text-sm transition ${
                  p === safePage
                    ? 'bg-primary-500/30 text-primary-300 border border-primary-500/40'
                    : 'bg-white/5 border border-white/10 text-gray-400 hover:bg-white/10'
                }`}
              >
                {p + 1}
              </button>
            ))}
            <button
              onClick={() => goToPage(safePage + 1)}
              disabled={safePage >= totalPages - 1}
              className="p-2 rounded-full bg-white/5 border border-white/10 text-gray-300 hover:bg-white/10 transition disabled:opacity-30"
              aria-label="Página siguiente"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Modal: links para compartir */}
        {share && (
          <div className="fixed inset-0 z-[100] [&>div]:max-h-[calc(100dvh-2rem)] [&>div]:overflow-y-auto bg-black/70 flex items-center justify-center p-4" onClick={() => setShare(null)}>
            <div className="bg-surface rounded-2xl p-6 border border-white/10 max-w-lg w-full" onClick={e => e.stopPropagation()}>
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-lg font-semibold">Evidencia del incidente #{share.incident_id}</h3>
                <button onClick={() => setShare(null)} className="text-gray-400 hover:text-white"><X className="w-5 h-5" /></button>
              </div>
              <p className="text-xs text-gray-500 mb-4">Enlaces firmados — expiran {new Date(share.expires_at).toLocaleString('es-PE')}. Cada descarga queda registrada.</p>
              <div className="space-y-2 max-h-64 overflow-y-auto">
                {share.links.map((l, idx) => (
                  <div key={idx} className="flex items-center justify-between gap-2 bg-white/5 rounded-lg px-3 py-2">
                    <span className="text-xs text-gray-300">{l.kind} · evento {l.event_id}</span>
                    <button onClick={() => copy(l.url)} className="text-primary-300 hover:text-white"><Copy className="w-4 h-4" /></button>
                  </div>
                ))}
              </div>
              <a href={share.whatsapp} target="_blank" rel="noreferrer"
                className="mt-4 inline-flex items-center gap-2 w-full justify-center px-4 py-2.5 rounded-full bg-green-600 text-sm font-semibold hover:bg-green-500 transition">
                <MessageCircle className="w-4 h-4" /> Enviar por WhatsApp
              </a>
            </div>
          </div>
        )}

        {/* Modal: reportar sospecha */}
        {showReport && (
          <div className="fixed inset-0 z-[100] [&>div]:max-h-[calc(100dvh-2rem)] [&>div]:overflow-y-auto bg-black/70 flex items-center justify-center p-4" onClick={() => setShowReport(false)}>
            <div className="bg-surface rounded-2xl p-6 border border-white/10 max-w-lg w-full" onClick={e => e.stopPropagation()}>
              <h3 className="text-lg font-semibold mb-1">Reportar actividad sospechosa</h3>
              <p className="text-sm text-gray-400 mb-4">Podrás consultar el reporte y su estado en Mis incidencias.</p>
              {reportSuspension && (
                <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 mb-3 text-sm">
                  <p className="text-red-200 font-medium">
                    Reportes suspendidos hasta {new Date(reportSuspension.reports_suspended_until).toLocaleString('es-PE')}.
                  </p>
                  <p className="text-gray-300 mt-1">Motivo: {reportSuspension.reason}</p>
                  <Link to="/mi-cuenta" className="inline-flex mt-2 text-primary-300 underline underline-offset-4 hover:text-white">
                    Ver reportes y apelaciones
                  </Link>
                </div>
              )}
              {verifyReportPhone && (
                <p role="alert" className="text-sm mb-3">
                  Verifica tu teléfono en{' '}
                  <Link to="/perfil" target="_blank" rel="noopener" className="text-primary-300 underline">Mi perfil</Link>
                  {' '}y vuelve a enviar este reporte.
                </p>
              )}
              <form onSubmit={handleReport} className="space-y-3">
                <textarea
                  required minLength={5} maxLength={500} rows={4}
                  placeholder="¿Qué viste? (ej. persona merodeando la puerta, ruido extraño…)"
                  value={reportText}
                  onChange={e => setReportText(e.target.value)}
                  className="w-full px-4 py-2.5 rounded-lg bg-white/5 border border-white/10 text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable resize-none"
                />
                <div className="flex gap-2">
                  <button type="button" onClick={() => setShowReport(false)}
                    className="flex-1 px-4 py-2.5 rounded-full bg-white/5 border border-white/10 text-gray-300">Cancelar</button>
                  <button type="submit" disabled={sending}
                    className="flex-1 px-4 py-2.5 rounded-full bg-linear-to-r from-primary-500 to-accent-500 font-semibold disabled:opacity-50">
                    {sending ? 'Enviando…' : 'Reportar'}
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}

        {media && <MediaModal event={media.event} kind={media.kind} onClose={() => setMedia(null)} />}

        <ConfirmDialog
          open={confirmDel !== null}
          title={`¿Eliminar el incidente #${confirmDel}?`}
          message="Los eventos y la evidencia de la cámara se conservan."
          confirmLabel={deleting ? 'Eliminando…' : 'Eliminar'}
          busy={deleting}
          onConfirm={confirmDelete}
          onCancel={() => setConfirmDel(null)}
        />
      </div>
    </div>
  )
}
