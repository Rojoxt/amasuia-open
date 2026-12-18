import { useEffect, useState } from 'react'
import { useParams, Link, useLocation } from 'react-router-dom'
import { AlertTriangle, ArrowLeft, Eye, Film, CheckCircle2, Clock } from 'lucide-react'
import toast from 'react-hot-toast'

import IntranetNavbar from '../components/IntranetNavbar'
import { Thumb, MediaModal } from '../components/media'
import GrantPanel from '../components/GrantPanel'
import ReportAppeals from '../components/ReportAppeals'
import { vigilanciaAPI } from '../services/api'
import { getIncidentTypeLabel, getSeverityLabel } from '../lib/utils'
import Spinner from '../components/Spinner'

const STATUS = {
  open: { label: 'Abierta — en revisión por la central', cls: 'text-yellow-300' },
  confirmed: { label: 'Confirmada', cls: 'text-orange-300' },
  tracking: { label: 'En rastreo por la central', cls: 'text-orange-300' },
  resolved: { label: 'Resuelta', cls: 'text-green-300' },
  false_positive: { label: 'Falso positivo', cls: 'text-gray-400' },
  expired: { label: 'Expirada — sin actividad reciente', cls: 'text-gray-400' },
}

export default function IncidenteDetalle() {
  const { id } = useParams()
  const { hash } = useLocation()
  const [incident, setIncident] = useState(null)
  const [loading, setLoading] = useState(true)
  const [notFound, setNotFound] = useState(false)
  const [media, setMedia] = useState(null)

  useEffect(() => {
    vigilanciaAPI.getMyIncidentDetail(id)
      .then(r => setIncident(r.data))
      .catch(e => {
        if (e.response?.status === 403 || e.response?.status === 404) setNotFound(true)
        else toast.error('No se pudo cargar la incidencia')
      })
      .finally(() => setLoading(false))
  }, [id])

  const st = STATUS[incident?.status] || STATUS.open

  return (
    <div className="min-h-screen bg-linear-to-br from-slate-950 via-slate-900 to-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-3xl mx-auto px-4 pt-32 pb-20">
        <Link to="/mis-incidencias" className="inline-flex items-center gap-2 text-sm text-gray-400 hover:text-white mb-6">
          <ArrowLeft className="w-4 h-4" /> Mis incidencias
        </Link>

        {(hash === '#apelaciones' || incident?.kind === 'citizen_report') && (
          <ReportAppeals key={id} incidentId={Number(id)} />
        )}
        {loading ? (
          <Spinner className="py-10" />
        ) : notFound ? (
          <div className="glass rounded-2xl p-8 border border-white/10 text-center text-gray-400">
            Incidencia no encontrada o no pertenece a tu sitio.
          </div>
        ) : (
          <>
            <div className="glass rounded-2xl p-6 border border-white/10 mb-6">
              <h1 className="text-2xl font-bold flex items-center gap-3">
                <AlertTriangle className="w-6 h-6 text-primary-400" />
                Incidencia #{incident.id} — {getIncidentTypeLabel(incident.kind)}
              </h1>
              <div className="mt-3 flex items-center gap-2 text-sm">
                {incident.status === 'resolved' || incident.status === 'false_positive'
                  ? <CheckCircle2 className="w-4 h-4 text-green-400" />
                  : <Clock className="w-4 h-4 text-yellow-400" />}
                <span className={st.cls}>{st.label}</span>
              </div>
              <dl className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
                <div><dt className="text-gray-500">Abierta</dt>
                  <dd>{new Date(incident.opened_at).toLocaleString('es-PE')}</dd></div>
                {incident.resolved_at && (
                  <div><dt className="text-gray-500">Resuelta</dt>
                    <dd>{new Date(incident.resolved_at).toLocaleString('es-PE')}</dd></div>
                )}
                {incident.detection_camera_name && (
                  <div><dt className="text-gray-500">Cámara</dt><dd>{incident.detection_camera_name}</dd></div>
                )}
                <div><dt className="text-gray-500">Severidad</dt><dd>{getSeverityLabel(incident.severity)}</dd></div>
                {(incident.district_name || incident.district_code) && (
                  <div><dt className="text-gray-500">Distrito</dt>
                    <dd>{incident.district_name || incident.district_code}</dd></div>
                )}
              </dl>
              {incident.resolution_note && (
                <p className="mt-4 text-sm text-gray-300 bg-white/5 rounded-lg p-3">
                  <span className="text-gray-500">Nota de la central:</span> {incident.resolution_note}
                </p>
              )}
            </div>

            <GrantPanel incidentId={incident.id} events={incident.events} />

            <h2 className="text-lg font-semibold mb-3 mt-4">Línea de tiempo</h2>
            {incident.events.length === 0 ? (
              <p className="text-gray-400 text-sm">Sin eventos asociados.</p>
            ) : (
              <div className="space-y-2">
                {incident.events.map(ev => (
                  <div key={ev.id} className="glass rounded-xl p-4 border border-white/10 flex items-center justify-between gap-4">
                    <div className="flex items-center gap-3 min-w-0">
                      {(ev.has_snapshot || ev.has_clip) && (
                        <button
                          onClick={() => setMedia({ event: ev, kind: ev.has_clip ? 'clip_web' : 'snapshot' })}
                          className="w-24 shrink-0 rounded-lg overflow-hidden border border-white/10 hover:border-primary-500/40 transition"
                        >
                          <Thumb event={ev} />
                        </button>
                      )}
                      <div className="min-w-0">
                        <p className="text-sm font-medium">{ev.camera_name} · {ev.source}</p>
                        <p className="text-xs text-gray-500">
                          {new Date(ev.ts).toLocaleString('es-PE')}
                          {ev.objects?.length > 0 && ` · ${ev.objects.map(o => o.class).join(', ')}`}
                          {ev.media_missing && ' · archivo purgado'}
                        </p>
                      </div>
                    </div>
                    <div className="flex gap-2 shrink-0">
                      {ev.has_snapshot && (
                        <button onClick={() => setMedia({ event: ev, kind: 'snapshot' })}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full bg-white/5 border border-white/10 text-xs text-primary-300 hover:bg-white/10">
                          <Eye className="w-3.5 h-3.5" /> Foto
                        </button>
                      )}
                      {ev.has_clip && (
                        <button onClick={() => setMedia({ event: ev, kind: 'clip' })}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full bg-white/5 border border-white/10 text-xs text-primary-300 hover:bg-white/10">
                          <Film className="w-3.5 h-3.5" /> Clip
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        )}
        {media && <MediaModal event={media.event} kind={media.kind} onClose={() => setMedia(null)} />}
      </div>
    </div>
  )
}
