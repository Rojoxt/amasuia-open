import { useState } from 'react'
import { ChevronDown, ChevronUp, KeyRound, Search } from 'lucide-react'

import RetroResults from './RetroResults'
import { storageStatus } from '../../lib/e2e'

const CLASS_OPTIONS = [
  { value: 'dog', label: 'Perrito / perro' },
  { value: 'person', label: 'Persona' },
  { value: 'cat', label: 'Gato' },
  { value: 'car', label: 'Vehículo' },
  { value: '', label: 'Cualquier movimiento' },
]

const STATUS_LABEL = {
  pending: 'Esperando aprobación',
  partial: 'Coincidencias parciales',
  fulfilled: 'Completada',
  no_match: 'Sin coincidencias',
  no_cameras: 'Sin cámaras disponibles',
  denied: 'Rechazada',
  expired: 'Expirada',
}

function toLocalInput(date) {
  const pad = n => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function fmtShort(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString([], {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export default function CommunitySearchPanel({
  site,
  myRequests = [],
  helped = [],
  onCreateSearch,
}) {
  const [showForm, setShowForm] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [expandedId, setExpandedId] = useState(null)
  // La clave E2E del ciudadano vive en este dispositivo (o no) — sin
  // ella los matches no se pueden ni sellar ni descifrar aquí.
  const noLocalKey = storageStatus() === 'none'

  const now = new Date()
  const twoHoursAgo = new Date(now.getTime() - 2 * 3600 * 1000)
  const [form, setForm] = useState({
    class_hint: 'dog',
    ts_from: toLocalInput(twoHoursAgo),
    ts_to: toLocalInput(now),
    radius_m: 300,
    note: '',
    lat: '',
    lon: '',
  })

  const siteLat = site?.location?.coordinates?.[1]
  const siteLon = site?.location?.coordinates?.[0]

  const useGps = () => {
    if (!navigator.geolocation) return
    navigator.geolocation.getCurrentPosition(pos => {
      setForm(f => ({
        ...f,
        lat: pos.coords.latitude.toFixed(6),
        lon: pos.coords.longitude.toFixed(6),
      }))
    })
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    const lat = form.lat ? parseFloat(form.lat) : siteLat
    const lon = form.lon ? parseFloat(form.lon) : siteLon
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) return
    setSubmitting(true)
    const ok = await onCreateSearch({
      latitude: lat,
      longitude: lon,
      radius_m: Number(form.radius_m) || 300,
      class_hint: form.class_hint || null,
      note: form.note.trim() || null,
      ts_from: new Date(form.ts_from).toISOString(),
      ts_to: new Date(form.ts_to).toISOString(),
    })
    setSubmitting(false)
    if (ok) {
      setShowForm(false)
      setForm(f => ({ ...f, note: '' }))
    }
  }

  // Incluye solicitudes en tiempo real (forward) — vía WhatsApp o
  // botón rápido — además de las búsquedas históricas (retro).
  const mine = myRequests

  return (
    <div className="glass rounded-2xl p-6 border border-white/10 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold flex items-center gap-2">
            <Search className="w-5 h-5 text-primary-400" /> Red vecinal histórica
          </h2>
          <p className="text-xs text-gray-400 mt-0.5">
            Cada búsqueda corre dentro del equipo del dueño — sin coincidencia, ningún video sale de su casa.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowForm(v => !v)}
          className="px-3.5 py-1.5 rounded-full text-xs font-semibold bg-primary-500/20 text-primary-300 border border-primary-500/40 hover:bg-primary-500/30 transition"
        >
          {showForm ? 'Cancelar' : '+ Buscar en la red'}
        </button>
      </div>

      {showForm && (
        <form onSubmit={handleSubmit} className="rounded-xl p-4 bg-white/5 border border-white/10 space-y-3 text-sm">
          <p className="text-xs text-amber-300/90">
            La cobertura depende de las capturas de eventos guardadas por el agente de cada instalación (máx. 6h de ventana dentro de las últimas 48h, radio ≤500m). Solo las cámaras cercanas cuyos dueños aprueben revisarán su historial.
          </p>
          {noLocalKey && (
            <p className="text-xs text-rose-300/90 flex items-start gap-1.5">
              <KeyRound className="w-3.5 h-3.5 mt-0.5 shrink-0" />
              <span>
                No tienes tu clave de cifrado en este dispositivo: las coincidencias se sellan
                para tu clave y no podrás verlas. Configúrala primero en la sección
                «Cifrado de evidencia» en Configuración.
              </span>
            </p>
          )}
          <div className="grid sm:grid-cols-2 gap-3">
            <label className="block">
              <span className="text-xs text-gray-400">¿Qué buscas?</span>
              <select
                value={form.class_hint}
                onChange={e => setForm(f => ({ ...f, class_hint: e.target.value }))}
                className="mt-1 w-full rounded-lg bg-slate-900 border border-white/15 px-3 py-2 text-sm"
              >
                {CLASS_OPTIONS.map(o => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="text-xs text-gray-400">Radio (m, máx 500)</span>
              <input
                type="number"
                min={50}
                max={500}
                step={50}
                value={form.radius_m}
                onChange={e => setForm(f => ({ ...f, radius_m: e.target.value }))}
                className="mt-1 w-full rounded-lg bg-slate-900 border border-white/15 px-3 py-2 text-sm"
              />
            </label>
            <label className="block">
              <span className="text-xs text-gray-400">Desde</span>
              <input
                type="datetime-local"
                required
                value={form.ts_from}
                onChange={e => setForm(f => ({ ...f, ts_from: e.target.value }))}
                className="mt-1 w-full rounded-lg bg-slate-900 border border-white/15 px-3 py-2 text-sm"
              />
            </label>
            <label className="block">
              <span className="text-xs text-gray-400">Hasta</span>
              <input
                type="datetime-local"
                required
                value={form.ts_to}
                onChange={e => setForm(f => ({ ...f, ts_to: e.target.value }))}
                className="mt-1 w-full rounded-lg bg-slate-900 border border-white/15 px-3 py-2 text-sm"
              />
            </label>
          </div>
          <label className="block">
            <span className="text-xs text-gray-400">Descripción breve (visible al dueño que decide ayudar)</span>
            <input
              type="text"
              maxLength={500}
              placeholder="Ej. Se perdió mi perrita marrón cerca del parque"
              value={form.note}
              onChange={e => setForm(f => ({ ...f, note: e.target.value }))}
              className="mt-1 w-full rounded-lg bg-slate-900 border border-white/15 px-3 py-2 text-sm"
            />
          </label>
          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <div className="flex items-center gap-2 text-xs text-gray-400">
              <span>
                Ubicación: {form.lat && form.lon ? `${form.lat}, ${form.lon}` : (Number.isFinite(siteLat) ? 'ubicación de tu sitio' : 'sin coordenadas')}
              </span>
              <button
                type="button"
                onClick={useGps}
                className="underline text-primary-300 hover:text-primary-200"
              >
                Usar mi GPS
              </button>
            </div>
            <button
              type="submit"
              disabled={submitting || (!form.lat && !Number.isFinite(siteLat))}
              className="px-4 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 disabled:opacity-50 text-white font-semibold text-xs transition"
            >
              {submitting ? 'Enviando…' : 'Enviar solicitud (máx 3/día)'}
            </button>
          </div>
        </form>
      )}

      {mine.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold text-gray-200 mb-2">Mis solicitudes recientes</h3>
          <div className="space-y-1.5">
            {mine.slice(0, 5).map(r => {
              const hasResults = r.fulfilled_count > 0
              const open = expandedId === r.id
              const coverage = r.coverage
              const hasGap = coverage && (coverage.without_history > 0 || coverage.incomplete > 0)
              const noReview = hasGap && coverage.reviewed === 0 && !hasResults
              const statusLabel = noReview && ['partial', 'no_match'].includes(r.status)
                ? (coverage.incomplete > 0 ? 'Revisión incompleta' : 'Sin historial disponible')
                : STATUS_LABEL[r.status] || r.status
              return (
                <div key={r.id} className="rounded-lg bg-white/5 text-xs overflow-hidden">
                  <button
                    type="button"
                    disabled={!hasResults}
                    onClick={() => setExpandedId(open ? null : r.id)}
                    className={`w-full flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-left ${hasResults ? 'hover:bg-white/10 cursor-pointer' : 'cursor-default'} transition`}
                  >
                    <span className="text-gray-200">
                      {r.search_mode === 'retro'
                        ? <>{CLASS_OPTIONS.find(c => c.value === (r.class_hint || ''))?.label || 'Búsqueda'} · {fmtShort(r.ts_from)}–{fmtShort(r.ts_to)}</>
                        : <>Solicitud #{r.id} en tiempo real · {fmtShort(r.created_at)}</>}
                    </span>
                    <span className="text-gray-400 flex items-center gap-1.5">
                      {statusLabel}
                      {r.fulfilled_count > 0 ? ` (${r.fulfilled_count} cámara${r.fulfilled_count > 1 ? 's' : ''})` : ''}
                      {hasResults && (open ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />)}
                    </span>
                  </button>
                  {coverage && (coverage.reviewed > 0 || hasGap || coverage.limited > 0) && (
                    <p className="px-3 pb-2 text-gray-400">
                      {coverage.reviewed > 0 && `Historial revisado en ${coverage.reviewed} cámara${coverage.reviewed === 1 ? '' : 's'}. `}
                      {coverage.without_history > 0 && `Sin capturas disponibles en ${coverage.without_history} cámara${coverage.without_history === 1 ? '' : 's'}. `}
                      {coverage.incomplete > 0 && `Revisión incompleta en ${coverage.incomplete} cámara${coverage.incomplete === 1 ? '' : 's'}. `}
                      {coverage.limited > 0 && `Se alcanzó el límite de resultados en ${coverage.limited} cámara${coverage.limited === 1 ? '' : 's'}.`}
                    </p>
                  )}
                  {open && hasResults && (
                    <div className="px-3 pb-3">
                      <RetroResults requestId={r.id} />
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </div>
      )}

      {helped.length > 0 && (
        <p className="text-xs text-gray-500">
          Tus cámaras han colaborado en {helped.length} solicitud{helped.length > 1 ? 'es' : ''} vecinal{helped.length > 1 ? 'es' : ''} reciente{helped.length > 1 ? 's' : ''}.
        </p>
      )}
    </div>
  )
}
