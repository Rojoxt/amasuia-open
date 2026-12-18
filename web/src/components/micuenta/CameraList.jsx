import { useState, useCallback } from 'react'
import { Link } from 'react-router-dom'
import { MapPin, Key, Copy, Pencil, Trash2, Power, AlertTriangle, X, HeartHandshake, Search, ChevronDown, ChevronUp, Timer, CheckSquare } from 'lucide-react'
import { COPY, DWELL_OPTIONS, dwellState } from '../../lib/cameraPatterns'
import { useLiveFrame } from '../../hooks/useLiveFrame'
import { vigilanciaAPI } from '../../services/api'
import Spinner from '../Spinner'

// Vista rápida en vivo: click en la tarjeta abre el frame más reciente
// de la cámara, refrescado cada ~3s — el ciudadano no tiene que ir a
// /en-vivo para confirmar que la cámara ve lo que debe ver.
function LiveCamModal({ camera, onClose }) {
  const fetchFrame = useCallback(() => vigilanciaAPI.getMyLiveFrame(camera.id), [camera.id])
  const { url, ageS, failed } = useLiveFrame(fetchFrame, 3000)
  return (
    <div className="fixed inset-0 z-[100] [&>div]:max-h-[calc(100dvh-2rem)] [&>div]:overflow-y-auto bg-black/80 flex items-center justify-center p-4" onClick={onClose}>
      <div className="max-w-2xl w-full rounded-2xl border border-white/10 bg-slate-900 overflow-hidden"
        onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between px-4 py-3 border-b border-white/10">
          <h3 className="font-medium text-sm truncate">{camera.name}</h3>
          <div className="flex items-center gap-3">
            {url && ageS != null && ageS >= 0 && (
              <span className="text-[11px] text-gray-500">hace {ageS}s</span>
            )}
            <button type="button" onClick={onClose} aria-label="Cerrar" className="text-gray-500 hover:text-white">
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>
        <div className="aspect-video bg-slate-950 flex items-center justify-center">
          {url ? (
            <img src={url} alt={`En vivo: ${camera.name}`} className="w-full h-full object-contain" />
          ) : (
            <p className="text-sm text-gray-500 px-6 text-center">
              {failed
                ? 'Sin frame — el edge no ha publicado video de esta cámara todavía.'
                : <Spinner inline size="sm" />}
            </p>
          )}
        </div>
        <p className="px-4 py-2.5 text-[11px] text-gray-600 border-t border-white/5">
          Vista rápida — para stream continuo y todas tus cámaras, abre <Link to="/en-vivo" className="text-primary-400 hover:underline">En vivo</Link>.
        </p>
      </div>
    </div>
  )
}

// Confirm destructivo: exige escribir el nombre exacto de la cámara —
// el soft-delete ya borró cámaras por accidente con el doble-clic inline.
function DeleteCameraModal({ camera, busy, onConfirm, onClose }) {
  const [typed, setTyped] = useState('')
  const canDelete = typed.trim() === camera.name && !busy
  return (
    <div className="fixed inset-0 z-[100] [&>div]:max-h-[calc(100dvh-2rem)] [&>div]:overflow-y-auto bg-black/70 flex items-center justify-center p-4"
      onClick={onClose}>
      <div className="max-w-md w-full rounded-2xl border border-white/10 bg-slate-900 p-6"
        onClick={e => e.stopPropagation()}>
        <div className="flex items-start justify-between mb-3">
          <h3 className="text-lg font-semibold flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-amber-400" /> Eliminar cámara
          </h3>
          <button type="button" onClick={onClose} aria-label="Cerrar" className="text-gray-500 hover:text-white">
            <X className="w-5 h-5" />
          </button>
        </div>
        <p className="text-sm text-gray-300 mb-1">
          Vas a eliminar <span className="font-medium text-white">{camera.name}</span>.
        </p>
        <p className="text-xs text-gray-400 mb-4">
          Dejará de recibir eventos y saldrá del inventario. La evidencia ya
          firmada se conserva, pero no podrás recuperar la cámara desde la app.
        </p>
        <p className="text-xs text-gray-500 mb-1.5">
          Escribe <span className="font-mono text-gray-300">{camera.name}</span> para confirmar:
        </p>
        <input autoFocus value={typed} onChange={e => setTyped(e.target.value)}
          placeholder={camera.name}
          className="w-full px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-white placeholder-gray-600 focus:border-red-500/60 outline-none focusable mb-4" />
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose}
            className="px-3 py-1.5 rounded-lg text-sm text-gray-400 hover:bg-white/10 transition">
            Cancelar
          </button>
          <button type="button" onClick={onConfirm} disabled={!canDelete}
            className="px-3 py-1.5 rounded-lg text-sm font-medium bg-red-600 hover:bg-red-700 text-white transition disabled:opacity-40 disabled:cursor-not-allowed">
            {busy ? 'Eliminando…' : 'Eliminar definitivamente'}
          </button>
        </div>
      </div>
    </div>
  )
}

// Confirm de borrado masivo: no hay nombre único que teclear — se
// exige la palabra ELIMINAR y se muestran las primeras cámaras
// afectadas para que el gesto sea consciente (issue #206.4).
function BulkDeleteModal({ cameras, busy, onConfirm, onClose }) {
  const [typed, setTyped] = useState('')
  const canDelete = typed.trim().toUpperCase() === 'ELIMINAR' && !busy
  const preview = cameras.slice(0, 5)
  return (
    <div className="fixed inset-0 z-[100] [&>div]:max-h-[calc(100dvh-2rem)] [&>div]:overflow-y-auto bg-black/70 flex items-center justify-center p-4"
      onClick={onClose}>
      <div className="max-w-md w-full rounded-2xl border border-white/10 bg-slate-900 p-6"
        onClick={e => e.stopPropagation()}>
        <div className="flex items-start justify-between mb-3">
          <h3 className="text-lg font-semibold flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-amber-400" /> Eliminar {cameras.length} cámaras
          </h3>
          <button type="button" onClick={onClose} aria-label="Cerrar" className="text-gray-500 hover:text-white">
            <X className="w-5 h-5" />
          </button>
        </div>
        <p className="text-sm text-gray-300 mb-1">
          Vas a eliminar {cameras.length} cámaras:
        </p>
        <ul className="text-xs text-gray-400 mb-2 list-disc list-inside">
          {preview.map(c => <li key={c.id} className="truncate">{c.name}</li>)}
          {cameras.length > preview.length && <li>…y {cameras.length - preview.length} más</li>}
        </ul>
        <p className="text-xs text-gray-400 mb-4">
          Saldrán del inventario y dejarán de recibir eventos. La evidencia
          firmada se conserva.
        </p>
        <p className="text-xs text-gray-500 mb-1.5">
          Escribe <span className="font-mono text-gray-300">ELIMINAR</span> para confirmar:
        </p>
        <input autoFocus value={typed} onChange={e => setTyped(e.target.value)}
          placeholder="ELIMINAR"
          className="w-full px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-white placeholder-gray-600 focus:border-red-500/60 outline-none focusable mb-4" />
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose}
            className="px-3 py-1.5 rounded-lg text-sm text-gray-400 hover:bg-white/10 transition">
            Cancelar
          </button>
          <button type="button" onClick={onConfirm} disabled={!canDelete}
            className="px-3 py-1.5 rounded-lg text-sm font-medium bg-red-600 hover:bg-red-700 text-white transition disabled:opacity-40 disabled:cursor-not-allowed">
            {busy ? 'Eliminando…' : `Eliminar ${cameras.length} cámaras`}
          </button>
        </div>
      </div>
    </div>
  )
}

// Lista de cámaras en formato compacto con selección múltiple y
// acciones masivas (issue #206): con decenas de cámaras por sitio no
// es viable operar una por una. El detalle vive en el editor que se
// abre con "Editar"; ubicación y orientación se editan unificadas en
// el mapa (/mapa-camaras), no aquí.
export default function CameraList({
  cameras, RULE_CLASSES, classesRule, camRules,
  nameEdit, setNameEdit, camBusy, confirmDel, setConfirmDel,
  pushUrl,
  onToggleAssist, onSaveCamName, onToggleActive, onDelete,
  onToggleRuleClass, onSetDwell, onBulkAction, onPushToken,
}) {
  const [query, setQuery] = useState('')
  const [editId, setEditId] = useState(null)
  const [sel, setSel] = useState(() => new Set())
  const [selMode, setSelMode] = useState(false)
  const [liveId, setLiveId] = useState(null)
  const [confirmBulkDel, setConfirmBulkDel] = useState(false)
  const [bulkBusy, setBulkBusy] = useState(false)
  const [showAdvanced, setShowAdvanced] = useState(false)

  if (cameras.length === 0) return null

  const q = query.trim().toLowerCase()
  const visible = q
    ? cameras.filter(c =>
        [c.name, c.brand, c.model].filter(Boolean).join(' ').toLowerCase().includes(q))
    : cameras

  const toggleEdit = (id) => {
    setEditId(editId === id ? null : id)
    if (editId !== id) setNameEdit(null)
  }

  const toggleSel = (id) => {
    setSel(s => {
      const next = new Set(s)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const allVisibleSel = visible.length > 0 && visible.every(c => sel.has(c.id))
  const toggleSelectAll = () => {
    setSel(s => {
      if (allVisibleSel) {
        const next = new Set(s)
        visible.forEach(c => next.delete(c.id))
        return next
      }
      return new Set([...s, ...visible.map(c => c.id)])
    })
  }

  const selected = cameras.filter(c => sel.has(c.id))

  // Click en la tarjeta: en modo selección marca/desmarca; en modo
  // normal abre la vista rápida en vivo.
  const cardClick = (id) => {
    if (selMode) toggleSel(id)
    else setLiveId(id)
  }

  const exitSelMode = () => {
    setSelMode(false)
    setSel(new Set())
  }

  const runBulk = async (action) => {
    setBulkBusy(true)
    try {
      await onBulkAction([...sel], action)
      if (action === 'delete') {
        setSel(new Set())
        setConfirmBulkDel(false)
      }
    } finally {
      setBulkBusy(false)
    }
  }

  return (
    <div className="glass rounded-2xl p-6 border border-white/10">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <h2 className="text-xl font-semibold">
          Mis cámaras ({cameras.length})
        </h2>
        <div className="flex items-center gap-2 w-full sm:w-auto">
          <div className="flex items-center gap-2 rounded-lg bg-white/5 border border-white/10 px-2.5 py-1.5 flex-1 sm:w-64">
            <Search className="w-3.5 h-3.5 text-gray-500 shrink-0" />
            <input
              value={query}
              onChange={e => setQuery(e.target.value)}
              placeholder="Buscar por nombre o marca"
              className="w-full bg-transparent text-sm text-white placeholder-gray-600 focus:outline-none"
            />
            {q && (
              <button onClick={() => setQuery('')} aria-label="Limpiar búsqueda"
                className="text-gray-500 hover:text-white">
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
          {/* Modo selección: los checkboxes no existen hasta que el
              usuario pide seleccionar — fuera de ese modo la grilla
              está limpia y el click abre el video en vivo. */}
          {selMode ? (
            <button type="button" onClick={toggleSelectAll}
              className="shrink-0 text-xs px-3 py-1.5 rounded-lg bg-primary-500/15 border border-primary-500/30 text-primary-300 hover:bg-primary-500/25 transition whitespace-nowrap">
              {allVisibleSel ? 'Quitar selección' : 'Seleccionar todas'}
            </button>
          ) : (
            <button type="button" onClick={() => setSelMode(true)}
              className="shrink-0 flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-gray-400 hover:text-white hover:bg-white/10 transition whitespace-nowrap">
              <CheckSquare className="w-3.5 h-3.5" /> Seleccionar
            </button>
          )}
        </div>
      </div>

      {/* Barra de acciones masivas — solo en modo selección con selección. */}
      {selMode && (
        <div className="flex flex-wrap items-center gap-2 mb-3">
          {sel.size > 0 && (
            <>
              <span className="text-xs text-primary-300 font-medium">{sel.size} seleccionada{sel.size === 1 ? '' : 's'}</span>
              <button type="button" disabled={bulkBusy}
                onClick={() => runBulk('activate')}
                className="text-xs px-2.5 py-1 rounded-lg text-green-300 bg-green-500/10 hover:bg-green-500/20 transition disabled:opacity-50">
                Activar
              </button>
              <button type="button" disabled={bulkBusy}
                onClick={() => runBulk('deactivate')}
                className="text-xs px-2.5 py-1 rounded-lg text-gray-300 bg-white/5 hover:bg-white/10 transition disabled:opacity-50">
                Desactivar
              </button>
              <button type="button" disabled={bulkBusy}
                onClick={() => setConfirmBulkDel(true)}
                className="text-xs px-2.5 py-1 rounded-lg text-red-300 bg-red-500/10 hover:bg-red-500/20 transition disabled:opacity-50">
                Eliminar
              </button>
            </>
          )}
          <button type="button" onClick={exitSelMode}
            className="text-xs px-2.5 py-1 rounded-lg text-gray-500 hover:text-white hover:bg-white/10 transition ml-auto">
            ✕ Salir de selección
          </button>
        </div>
      )}

      {visible.length === 0 && (
        <p className="text-sm text-gray-500 py-3">Ninguna cámara calza con «{query}».</p>
      )}

      {/* Grid de tarjetas — al editar, la tarjeta abarca todo el ancho. */}
      <div className="grid sm:grid-cols-2 gap-2">
        {visible.map(c => {
          const open = editId === c.id
          const dwell = dwellState(camRules?.[c.id])
          return (
          <div key={c.id} className={`rounded-lg bg-white/5 border transition ${sel.has(c.id) ? 'border-primary-500/50' : 'border-white/10'} ${open ? 'sm:col-span-2' : ''}`}>
            {/* Tarjeta compacta: checkbox solo en modo selección; el
                click abre el video en vivo (o marca en modo selección) */}
            <div className="px-3 py-2.5 cursor-pointer" onClick={() => cardClick(c.id)}
              title={selMode ? undefined : 'Ver en vivo'}>
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  {selMode && (
                    <input type="checkbox" checked={sel.has(c.id)} onChange={() => toggleSel(c.id)}
                      onClick={e => e.stopPropagation()}
                      aria-label={`Seleccionar ${c.name}`}
                      className="accent-primary-500 w-3.5 h-3.5 shrink-0" />
                  )}
                  <span
                    title={c.status === 'active' ? 'Activa' : 'Inactiva'}
                    className={`w-2.5 h-2.5 rounded-full shrink-0 ${
                      c.status === 'active' ? 'bg-green-400' : 'bg-red-400/70'}`}
                  />
                  <p className="font-medium text-sm truncate" title={c.name}>{c.name}</p>
                </div>
                <button onClick={(e) => { e.stopPropagation(); toggleEdit(c.id) }}
                  className={`flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg transition shrink-0 ${
                    open
                      ? 'text-primary-300 bg-primary-500/15'
                      : 'text-gray-400 hover:text-white hover:bg-white/10'}`}>
                  {open ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  {open ? 'Cerrar' : 'Editar'}
                </button>
              </div>
              <div className={`flex items-center gap-1.5 mt-1.5 flex-wrap ${selMode ? 'pl-5' : ''}`}>
                <span className="text-[10px] font-semibold uppercase tracking-wide px-1.5 py-0.5 rounded bg-primary-500/15 border border-primary-500/30 text-primary-300">
                  {c.brand || 'genérica'}
                </span>
                {c.model && (
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-white/5 border border-white/10 text-gray-400 truncate max-w-[10rem]">
                    {c.model}
                  </span>
                )}
                {c.location ? (
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-accent-500/10 border border-accent-500/30 text-accent-300 flex items-center gap-0.5"
                    title="Tiene ubicación propia en el mapa">
                    <MapPin className="w-2.5 h-2.5" /> ubicada
                  </span>
                ) : (
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/10 border border-amber-500/30 text-amber-400 flex items-center gap-0.5"
                    title="Sin ubicación — no aparece en el mapa policial">
                    <MapPin className="w-2.5 h-2.5" /> sin ubicación
                  </span>
                )}
              </div>
            </div>

            {/* Editor simplificado (feedback piloto): la tarjeta ya
                muestra marca/modelo en los chips — aquí solo lo
                accionable, un solo tamaño de texto, colores solo en
                los estados activos. */}
            {open && (
              <div className="px-3 pb-3 pt-3 border-t border-white/10 space-y-3" onClick={e => e.stopPropagation()}>
                {/* Nombre — inline, sin sección propia */}
                <div className="flex items-center gap-2 text-sm">
                  {nameEdit?.id === c.id ? (
                    <span className="flex items-center gap-1.5">
                      <input autoFocus value={nameEdit.name}
                        onChange={e => setNameEdit({ ...nameEdit, name: e.target.value })}
                        onKeyDown={e => e.key === 'Enter' && onSaveCamName()}
                        className="px-2 py-1 rounded bg-white/10 border border-white/20 text-sm w-56 outline-none focusable focus:border-primary-500" />
                      <button onClick={onSaveCamName} disabled={camBusy === c.id}
                        className="text-xs text-primary-400 hover:underline">Guardar</button>
                      <button onClick={() => setNameEdit(null)}
                        className="text-xs text-gray-500 hover:underline">✕</button>
                    </span>
                  ) : (
                    <>
                      <span className="truncate">{c.name}</span>
                      <button onClick={() => setNameEdit({ id: c.id, name: c.name })}
                        title="Renombrar cámara"
                        className="text-gray-500 hover:text-white transition shrink-0">
                        <Pencil className="w-3 h-3" />
                      </button>
                    </>
                  )}
                </div>

                {/* Alertas por patrón (issue #206.2): el ciudadano
                    quiere el patrón delictivo, no la clase cruda. Hoy
                    el edge soporta merodeo (dwell) sin geometría; el
                    filtro por clase queda como config avanzada. */}
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button type="button"
                      onClick={() => onSetDwell(c, dwell.active ? null : 30)}
                      disabled={camBusy === c.id}
                      title={COPY.dwell.help}
                      className={`flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg border transition disabled:opacity-50 ${
                        dwell.active
                          ? 'bg-primary-500/20 border-primary-500/50 text-primary-300'
                          : 'border-white/10 text-gray-400 hover:text-gray-200 hover:border-white/25'}`}>
                      <Timer className="w-3.5 h-3.5" />
                      {COPY.dwell.title}{dwell.active ? ` · ${dwell.seconds} s` : ''}
                    </button>
                    {dwell.active && (
                      <select
                        value={dwell.seconds}
                        disabled={camBusy === c.id}
                        onChange={e => onSetDwell(c, +e.target.value)}
                        className="text-xs bg-gray-800 border border-white/10 rounded-lg px-2 py-1.5 text-gray-300">
                        {DWELL_OPTIONS.map(s => (
                          <option key={s} value={s}>{s} s quieto</option>
                        ))}
                      </select>
                    )}
                  </div>
                  <button type="button" onClick={() => setShowAdvanced(o => !o)}
                    className="text-[11px] text-gray-500 hover:text-gray-300 mt-1.5 flex items-center gap-1 transition">
                    {showAdvanced ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                    Filtro avanzado por tipo de objeto
                  </button>
                  {showAdvanced && (
                    <div className="flex flex-wrap items-center gap-1 mt-1.5">
                      {RULE_CLASSES.map(([cls, label]) => {
                        const active = classesRule(c)?.config?.classes?.includes(cls)
                        return (
                          <button key={cls} onClick={() => onToggleRuleClass(c, cls)}
                            disabled={camBusy === c.id}
                            className={`text-[11px] px-2 py-0.5 rounded-full border transition disabled:opacity-50 ${
                              active
                                ? 'bg-primary-500/20 border-primary-500/50 text-primary-300'
                                : 'border-white/10 text-gray-500 hover:text-gray-300 hover:border-white/25'}`}>
                            {label}
                          </button>
                        )
                      })}
                      {!classesRule(c) && (
                        <span className="text-[10px] text-gray-600 ml-1">(todas)</span>
                      )}
                      <p className="w-full text-[10px] text-gray-600 mt-0.5">
                        Limita qué objetos suben a la nube — en la calle pasan muchos; úsalo solo si sabes lo que filtras.
                      </p>
                    </div>
                  )}
                </div>

                {/* Acciones principales — mismos estilos base, el
                    color solo comunica estado activo. Las acciones de
                    riesgo van aparte, pequeñas y sin énfasis. */}
                <div className="flex flex-wrap items-center gap-2">
                  <button onClick={() => onToggleAssist(c)}
                    title={COPY.assist.help}
                    className={`flex items-center gap-1 text-xs px-3 py-1.5 rounded-lg border transition ${
                      c.assist_reports
                        ? 'border-accent-500/40 bg-accent-500/10 text-accent-300'
                        : 'border-white/10 text-gray-400 hover:text-gray-200 hover:border-white/25'}`}>
                    <HeartHandshake className="w-3.5 h-3.5" />
                    {c.assist_reports ? COPY.assist.on : COPY.assist.off}
                  </button>
                  <button onClick={() => onPushToken(c.id)}
                    title={COPY.push.help}
                    className="flex items-center gap-1 text-xs px-3 py-1.5 rounded-lg border border-white/10 text-gray-400 hover:text-gray-200 hover:border-white/25 transition">
                    <Key className="w-3.5 h-3.5" /> {COPY.push.title}
                  </button>
                  <Link to={`/mapa-camaras?cam=${c.id}`}
                    title="Editar ubicación y orientación arrastrando sobre el mapa satelital"
                    className={`flex items-center gap-1 text-xs px-3 py-1.5 rounded-lg border transition ${
                      c.location
                        ? 'border-white/10 text-gray-400 hover:text-gray-200 hover:border-white/25'
                        : 'border-amber-500/40 bg-amber-500/10 text-amber-300'}`}>
                    <MapPin className="w-3.5 h-3.5" />
                    {c.location ? 'Editar en mapa' : 'Ubicar en mapa'}
                  </Link>
                </div>
                <div className="flex items-center gap-3 pt-1 border-t border-white/5">
                  <button onClick={() => onToggleActive(c)} disabled={camBusy === c.id}
                    title={c.status === 'active'
                      ? 'Desactivar — pausa detección sin perder la configuración'
                      : 'Reactivar cámara'}
                    className="flex items-center gap-1 text-[11px] text-gray-500 hover:text-gray-300 transition disabled:opacity-50">
                    <Power className="w-3 h-3" />
                    {c.status === 'active' ? 'Desactivar' : 'Activar'}
                  </button>
                  <button onClick={() => setConfirmDel(c.id)}
                    title="Eliminar cámara — la evidencia firmada se conserva"
                    className="flex items-center gap-1 text-[11px] text-gray-500 hover:text-red-300 transition">
                    <Trash2 className="w-3 h-3" /> Eliminar
                  </button>
                </div>
              </div>
            )}
          </div>
          )
        })}
      </div>

      {pushUrl && (
        <div className="mt-4 p-4 rounded-lg bg-white/5 border border-white/10">
          <p className="text-sm font-medium text-white mb-2 flex items-center gap-2">
            <Copy className="w-4 h-4 text-primary-400" /> URL de aviso instantáneo (se muestra una sola vez)
          </p>
          <code className="block text-xs bg-white/5 border border-white/10 text-gray-300 p-3 rounded break-all select-all">{pushUrl}</code>
          <p className="text-xs text-gray-400 mt-2">
            Configúrala en el menú del dispositivo (Alarm → HTTP POST). Cada evento
            genera un incidente — sin necesidad de agente edge.
          </p>
        </div>
      )}

      {liveId != null && cameras.find(c => c.id === liveId) && (
        <LiveCamModal
          key={liveId}
          camera={cameras.find(c => c.id === liveId)}
          onClose={() => setLiveId(null)}
        />
      )}

      {confirmDel != null && cameras.find(c => c.id === confirmDel) && (
        <DeleteCameraModal
          key={confirmDel}
          camera={cameras.find(c => c.id === confirmDel)}
          busy={camBusy === confirmDel}
          onConfirm={() => onDelete(cameras.find(c => c.id === confirmDel))}
          onClose={() => setConfirmDel(null)}
        />
      )}

      {confirmBulkDel && selected.length > 0 && (
        <BulkDeleteModal
          cameras={selected}
          busy={bulkBusy}
          onConfirm={() => runBulk('delete')}
          onClose={() => setConfirmBulkDel(false)}
        />
      )}
    </div>
  )
}
