import { useEffect, useState } from 'react'
import { FolderLock, Eye, Film, Play, CheckSquare, Square, Trash2 } from 'lucide-react'
import toast from 'react-hot-toast'

import { Thumb, MediaModal } from './media'
import { vigilanciaAPI } from '../services/api'
import Spinner from './Spinner'
import EmptyState from './EmptyState'
import ConfirmDialog from './ConfirmDialog'

// Galería de evidencia (snapshots/clips firmados). Se monta como
// pestaña de MisIncidencias — /mi-evidencia redirige aquí.
export default function EvidenceGallery() {
  const [events, setEvents] = useState([])
  const [loading, setLoading] = useState(true)
  const [media, setMedia] = useState(null) // {event, kind}
  const [onlyClips, setOnlyClips] = useState(false)
  const [selecting, setSelecting] = useState(false)
  const [selected, setSelected] = useState(new Set())
  const [deleting, setDeleting] = useState(false)
  const [confirmDel, setConfirmDel] = useState(false)

  useEffect(() => {
    vigilanciaAPI.getMyEvents()
      .then(r => setEvents(r.data.filter(e => e.has_snapshot || e.has_clip)))
      .catch(() => toast.error('No se pudo cargar la evidencia'))
      .finally(() => setLoading(false))
  }, [])

  const shown = onlyClips ? events.filter(e => e.has_clip) : events

  const toggleSelect = (id) =>
    setSelected(s => {
      const n = new Set(s)
      if (n.has(id)) n.delete(id); else n.add(id)
      return n
    })

  const exitSelecting = () => { setSelecting(false); setSelected(new Set()) }

  // El backend conserva el evento firmado + cadena; solo borra los
  // binarios. Eventos con caso abierto o entrega a autoridad se saltan.
  const deleteSelected = async () => {
    if (selected.size === 0) return
    setDeleting(true)
    try {
      const { data } = await vigilanciaAPI.purgeEventsMedia([...selected])
      setEvents(list => list.filter(e => !data.purged.includes(e.id)))
      const skipped = data.skipped || []
      toast.success(`${data.purged.length} evidencia(s) eliminadas`)
      if (skipped.length) {
        toast(`${skipped.length} omitidas: caso abierto o entregadas a la autoridad`, { icon: '⚠️' })
      }
      exitSelecting()
      setConfirmDel(false)
    } catch {
      toast.error('No se pudo eliminar')
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-2 flex-wrap gap-3">
        <h2 className="text-xl font-semibold flex items-center gap-3">
          <FolderLock className="w-6 h-6 text-primary-400" /> Evidencia guardada
        </h2>
        <div className="flex items-center gap-2">
          {selecting ? (
            <>
              <button onClick={() => setSelected(new Set(shown.map(e => e.id)))}
                className="px-3 py-2 rounded-full text-xs bg-white/5 border border-white/10 text-gray-300 hover:bg-white/10 transition">
                Todas
              </button>
              <button onClick={() => setConfirmDel(true)} disabled={selected.size === 0 || deleting}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-medium bg-red-600 hover:bg-red-700 text-white transition disabled:opacity-40">
                <Trash2 className="w-3.5 h-3.5" /> Eliminar ({selected.size})
              </button>
              <button onClick={exitSelecting}
                className="px-3 py-2 rounded-full text-xs bg-white/5 border border-white/10 text-gray-300 hover:bg-white/10 transition">
                Cancelar
              </button>
            </>
          ) : (
            <>
              <button
                onClick={() => setOnlyClips(o => !o)}
                className={`inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-medium border transition ${
                  onlyClips
                    ? 'bg-primary-500/20 text-primary-300 border-primary-500/40'
                    : 'bg-white/5 text-gray-400 border-white/10 hover:bg-white/10'}`}>
                <Film className="w-3.5 h-3.5" /> Solo con video
              </button>
              <button onClick={() => setSelecting(true)}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-medium border bg-white/5 text-gray-400 border-white/10 hover:bg-white/10 transition">
                <CheckSquare className="w-3.5 h-3.5" /> Seleccionar
              </button>
            </>
          )}
        </div>
      </div>
      <p className="text-sm text-gray-400 mb-6">
        Snapshots y clips firmados en el edge — toca una miniatura para verla completa.
      </p>
      {loading ? (
        <Spinner className="py-10" />
      ) : shown.length === 0 ? (
        <EmptyState
          icon={FolderLock}
          title="Sin evidencia todavía"
          hint="Cuando tus cámaras detecten algo, el snapshot y el clip firmados aparecen aquí."
        />
      ) : (
        <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
          {shown.map(ev => (
            <div key={ev.id}
              className={`glass rounded-xl overflow-hidden border group cursor-pointer transition ${
                selecting && selected.has(ev.id)
                  ? 'border-primary-500 ring-1 ring-primary-500'
                  : 'border-white/10 hover:border-primary-500/40'}`}
              onClick={() => selecting
                ? toggleSelect(ev.id)
                : setMedia({ event: ev, kind: ev.has_clip ? 'clip_web' : 'snapshot' })}>
              <div className="relative">
                <Thumb event={ev} />
                {selecting ? (
                  <span className="absolute top-2 left-2 text-white drop-shadow">
                    {selected.has(ev.id)
                      ? <CheckSquare className="w-5 h-5 text-primary-400" />
                      : <Square className="w-5 h-5 text-gray-400" />}
                  </span>
                ) : (
                  <div className="absolute inset-0 bg-black/0 group-hover:bg-black/40 transition flex items-center justify-center">
                    <span className="opacity-0 group-hover:opacity-100 transition inline-flex items-center gap-1.5 text-xs font-medium text-white bg-black/60 px-3 py-1.5 rounded-full">
                      {ev.has_clip ? <><Play className="w-3.5 h-3.5" /> Ver clip</> : <><Eye className="w-3.5 h-3.5" /> Ver foto</>}
                    </span>
                  </div>
                )}
                {ev.has_clip && (
                  <span className="absolute top-2 right-2 bg-black/60 rounded-full p-1">
                    <Film className="w-3.5 h-3.5 text-white" />
                  </span>
                )}
              </div>
              <div className="p-2.5">
                <p className="text-xs font-medium truncate">{ev.camera_name}</p>
                <p className="text-[11px] text-gray-500">
                  {new Date(ev.ts).toLocaleString('es-PE')}
                  {ev.objects?.length > 0 && ` · ${ev.objects.map(o => o.class).join(', ')}`}
                </p>
              </div>
            </div>
          ))}
        </div>
      )}
      {media && <MediaModal event={media.event} kind={media.kind} onClose={() => setMedia(null)} />}
      <ConfirmDialog
        open={confirmDel}
        title={`¿Eliminar ${selected.size} evidencia(s)?`}
        message="Se borran los archivos de foto/video. El registro firmado y la cadena de custodia se conservan."
        confirmLabel={deleting ? 'Eliminando…' : 'Eliminar'}
        busy={deleting}
        onConfirm={deleteSelected}
        onCancel={() => setConfirmDel(false)}
      />
    </div>
  )
}
