import { useState, useEffect, useCallback } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { ArrowLeft, Shield, ShieldCheck, ShieldAlert, ShieldQuestion, MapPin, Clock, CheckCircle, XCircle, Camera, Navigation, Radio, Gauge, Crosshair, FileDown, Package, Image as ImageIcon, ExternalLink, Copy, Link as LinkIcon, UserCheck, UserMinus, Share2 } from 'lucide-react'
import toast from 'react-hot-toast'
import { vigilanciaAPI, API_BASE_URL } from '../services/api'
import { formatTime, getSeverityColor, getIncidentTypeLabel, getStatusLabel } from '../lib/utils'
import Spinner from '../components/Spinner'
import EntregaWizard from '../components/EntregaWizard'
import ReportReview from '../components/ReportReview'

const MODE_LABELS = { foot: 'A pie', moto: 'Moto/bici', auto: 'Vehículo' }

export default function IncidentDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [incident, setIncident] = useState(null)
  const [tracking, setTracking] = useState(null)
  const [loading, setLoading] = useState(true)
  const [resolving, setResolving] = useState(false)
  const [note, setNote] = useState('')
  const [nearby, setNearby] = useState([])
  const [trackForm, setTrackForm] = useState({ class: 'person', color: '', direction: '' })
  const [trackingBusy, setTrackingBusy] = useState(false)
  const [evBusy, setEvBusy] = useState(null) // 'pkg' | 'pdf' | eventId
  const [pkgLinks, setPkgLinks] = useState(null)
  const [nearbyIncidents, setNearbyIncidents] = useState([])
  const [deliveries, setDeliveries] = useState([])
  const [delBusy, setDelBusy] = useState(null)

  const apiBase = API_BASE_URL

  // Evidencia: cada enlace es una EvidenceDelivery firmada con TTL —
  // auditada (acción 'export') y revocable desde el backend.
  // window.open debe llamarse dentro del click — tras un await el
  // navegador lo trata como popup no solicitado y lo bloquea en
  // silencio ("el botón no hace nada"). Abrimos la pestaña vacía en
  // el gesto del usuario y luego le asignamos la URL firmada.
  const openSignedTab = async (issue) => {
    const tab = window.open('about:blank', '_blank', 'noopener')
    try {
      const { data } = await issue()
      if (tab) tab.location.href = `${apiBase}${data.url}`
      else window.location.href = `${apiBase}${data.url}` // popup blocker total: navega en la misma
      return data
    } catch (e) {
      if (tab) tab.close()
      throw e
    }
  }

  const openEvidence = async (eventId) => {
    setEvBusy(eventId)
    try {
      await openSignedTab(() => vigilanciaAPI.issueEvidenceUrl(eventId, 'snapshot'))
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Sin snapshot para este evento')
    } finally { setEvBusy(null) }
  }

  const loadDeliveries = async () => {
    const dv = await vigilanciaAPI.getDeliveries(id).catch(() => null)
    if (dv) setDeliveries(dv.data)
  }

  const generatePackage = async () => {
    setEvBusy('pkg')
    try {
      const { data } = await vigilanciaAPI.getEvidencePackage(id)
      setPkgLinks(data.items || [])
      toast.success(`${data.items?.length || 0} enlace(s) firmados generados`)
      loadDeliveries()
      return true
    } catch (e) {
      toast.error(e.response?.data?.detail || 'No se pudo generar el paquete')
      return false
    } finally { setEvBusy(null) }
  }

  const generateComplaint = async () => {
    setEvBusy('pdf')
    try {
      const data = await openSignedTab(() => vigilanciaAPI.getComplaintPdf(id))
      toast.success(`Denuncia PDF generada — folio ${data.folio.slice(0, 12)}…`)
      loadDeliveries()
      return true
    } catch (e) {
      toast.error(e.response?.data?.detail || 'No se pudo generar la denuncia')
      return false
    } finally { setEvBusy(null) }
  }

  const revokeDelivery = async (deliveryId) => {
    setDelBusy(deliveryId)
    try {
      await vigilanciaAPI.revokeDelivery(deliveryId)
      toast.success('Enlace revocado — deja de servir aunque esté dentro del TTL')
      setDeliveries(list => list.map(d => d.id === deliveryId ? { ...d, revoked: true } : d))
    } catch (e) {
      toast.error(e.response?.data?.detail || 'No se pudo revocar el enlace')
    } finally { setDelBusy(null) }
  }

  const load = useCallback(async () => {
    try {
      const res = await vigilanciaAPI.getIncident(id)
      setIncident(res.data)
      const coords = res.data.location?.coordinates
      if (coords) {
        const nb = await vigilanciaAPI
          .getNearbyAuthorities(coords[1], coords[0])
          .catch(() => null)
        if (nb) setNearby(nb.data)
        // Incidentes cercanos — contexto operativo: qué más está
        // pasando alrededor (mismo autor, patrón de zona, etc.)
        const ni = await vigilanciaAPI
          .getNearbyIncidents(coords[1], coords[0], 2000)
          .catch(() => null)
        if (ni) setNearbyIncidents(ni.data.filter(i => i.id !== Number(id)).slice(0, 5))
      }
      const trk = await vigilanciaAPI.getIncidentTracking(id).catch(() => null)
      if (trk) setTracking(trk.data)
      const dv = await vigilanciaAPI.getDeliveries(id).catch(() => null)
      if (dv) setDeliveries(dv.data)
    } catch {
      toast.error('No se pudo cargar el incidente')
      navigate('/dashboard')
    } finally {
      setLoading(false)
    }
  }, [id, navigate])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    if (!incident?.events?.length) return
    let cancelled = false
    Promise.all(
      incident.events.map((ev) =>
        vigilanciaAPI.verifyEventEvidence(ev.id)
          .then((r) => [ev.id, r.data])
          .catch(() => [ev.id, 'error'])
      )
    ).then((entries) => { if (!cancelled) setCustody(Object.fromEntries(entries)) })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [incident?.id])


  const startTracking = async () => {
    setTrackingBusy(true)
    try {
      const attrs = { class: trackForm.class }
      if (trackForm.color.trim()) attrs.color = trackForm.color.trim()
      if (trackForm.direction.trim()) attrs.direction = trackForm.direction.trim()
      await vigilanciaAPI.startTracking(id, attrs)
      toast.success('Rastreo iniciado — el motor correlaciona cámaras federadas')
      load()
    } catch (e) {
      toast.error(e.response?.data?.detail || 'No se pudo iniciar el rastreo')
    } finally {
      setTrackingBusy(false)
    }
  }

  const closeSession = async (sessionId, action) => {
    setTrackingBusy(true)
    try {
      if (action === 'lost') {
        await vigilanciaAPI.markTrackingLost(sessionId)
        toast.success('Sesión marcada como perdida')
      } else {
        await vigilanciaAPI.resolveTracking(sessionId)
        toast.success('Sujeto capturado — sesión e incidente resueltos')
      }
      load()
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Error al actualizar la sesión')
    } finally {
      setTrackingBusy(false)
    }
  }

  const [assignBusy, setAssignBusy] = useState(false)
  // Panel de custodia (spec POLICIA-INTERFAZ §3.3): verificación de
  // integridad por evento — firma Ed25519, hash-chain atrás/adelante.
  // Cargada al montar: el efectivo debe VER que la evidencia es íntegra
  // antes de presentarla.
  const [custody, setCustody] = useState({}) // eventId -> verify result | 'error'
  const [custodyOpen, setCustodyOpen] = useState(null) // eventId expandido
  const [wizardOpen, setWizardOpen] = useState(false)
  // El operador toma/suelta el caso — assigned_to queda auditado;
  // con varios operadores evita doble despacho del mismo incidente.
  const toggleAssign = async () => {
    setAssignBusy(true)
    try {
      if (incident.assigned_to) {
        await vigilanciaAPI.unassignIncident(id)
        toast.success('Caso liberado')
      } else {
        await vigilanciaAPI.assignIncident(id)
        toast.success('Caso asignado a ti')
      }
      load()
    } catch (e) {
      toast.error(e.response?.data?.detail || 'No se pudo actualizar la asignación')
    } finally {
      setAssignBusy(false)
    }
  }

  const resolve = async (resolution) => {
    setResolving(true)
    try {
      await vigilanciaAPI.resolveIncident(id, { resolution, note: note || undefined })
      toast.success(resolution === 'resolved' ? 'Incidente resuelto' : 'Marcado falso positivo')
      load()
    } catch {
      toast.error('Error al resolver el incidente')
    } finally {
      setResolving(false)
    }
  }

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950">
        <Spinner size="lg" label="Cargando incidente" />
      </div>
    )
  }

  if (!incident) return null

  const isOpen = incident.status === 'open' || incident.status === 'tracking'

  // Stepper del flujo de atención (spec §3.3): recibido → en atención →
  // asignado → resuelto. false_positive es terminal alternativo.
  const isFP = incident.status === 'false_positive'
  const stepDone = {
    recibido: true,
    atencion: incident.status === 'tracking' || !!incident.assigned_to || !isOpen,
    asignado: !!incident.assigned_to || !isOpen,
    resuelto: !isOpen,
  }
  const steps = [
    { key: 'recibido', label: 'Recibido' },
    { key: 'atencion', label: incident.status === 'tracking' ? 'Rastreando' : 'En atención' },
    { key: 'asignado', label: 'Asignado' },
    { key: 'resuelto', label: isFP ? 'Falso positivo' : 'Resuelto' },
  ]
  const currentStep = !stepDone.atencion ? 0 : !stepDone.asignado ? 1 : !stepDone.resuelto ? 2 : 3

  return (
    <div className="min-h-screen bg-slate-950 text-white">
      <div className="max-w-4xl mx-auto p-4 space-y-4">
        <button onClick={() => navigate('/dashboard')} className="flex items-center text-primary-400 hover:text-primary-300">
          <ArrowLeft className="w-5 h-5 mr-2" />
          Volver al Dashboard
        </button>

        <div className="rounded-xl bg-white/5 border border-white/10 backdrop-blur p-4 sm:p-6">
          <div className="flex flex-wrap gap-3 items-start justify-between">
            <div>
              <h1 className="text-2xl font-bold text-white flex items-center">
                <Shield className="w-6 h-6 mr-2 text-accent-400" />
                {getIncidentTypeLabel(incident.kind)} #{incident.id}
              </h1>
              <div className="flex flex-wrap items-center gap-3 mt-2">
                <span className={`px-3 py-1 rounded text-sm font-medium ${getSeverityColor(incident.severity)}`}>
                  {incident.severity}
                </span>
                <span className="text-sm text-gray-400">{getStatusLabel(incident.status)}</span>
                {(incident.district_name || incident.district_code) && (
                  <span className="text-xs px-2 py-1 rounded bg-accent-500/10 text-accent-300">
                    {incident.district_name || `Distrito ${incident.district_code}`}
                  </span>
                )}
              </div>
            </div>
            <div className="text-right text-sm text-gray-400 space-y-1">
              <div className="flex items-center">
                <Clock className="w-4 h-4 mr-1" />
                {formatTime(incident.opened_at)}
              </div>
              {incident.location?.coordinates && (
                <div className="flex items-center">
                  <MapPin className="w-4 h-4 mr-1" />
                  {incident.location.coordinates[1].toFixed(5)},{' '}
                  {incident.location.coordinates[0].toFixed(5)}
                </div>
              )}
            </div>
          </div>

          {/* Stepper del flujo de atención */}
          <div className="mt-4 flex items-center overflow-x-auto">
            {steps.map((s, i) => {
              const done = i < currentStep || (i === 3 && stepDone.resuelto)
              const active = i === currentStep && !stepDone.resuelto
              return (
                <div key={s.key} className="flex items-center flex-1 last:flex-none">
                  <div className="flex flex-col items-center">
                    <div className={`w-6 h-6 rounded-full flex items-center justify-center text-[10px] font-bold border-2 transition-colors ${
                      done ? 'bg-green-500/20 border-green-500 text-green-400'
                      : active ? 'border-primary-400 text-primary-300 animate-pulse'
                      : 'border-slate-600 text-slate-500'
                    }`}>
                      {done ? '✓' : i + 1}
                    </div>
                    <span className={`text-[10px] mt-1 whitespace-nowrap ${done || active ? 'text-gray-200' : 'text-slate-500'}`}>
                      {s.label}
                    </span>
                  </div>
                  {i < steps.length - 1 && (
                    <div className={`flex-1 h-0.5 mx-1 mb-4 ${i < currentStep ? 'bg-green-500/50' : 'bg-slate-700'}`} />
                  )}
                </div>
              )
            })}
          </div>

          {incident.description && (
            <p className="mt-4 text-gray-200">{incident.description}</p>
          )}
          {incident.kind === 'citizen_report' && (
            <ReportReview key={incident.id} incidentId={incident.id} />
          )}

          <div className="mt-4 grid grid-cols-2 gap-4 text-sm">
            <div className="bg-white/5 rounded-lg p-3">
              <p className="text-gray-400 text-xs mb-1">Cámara origen</p>
              <p className="font-medium flex items-center">
                <Camera className="w-4 h-4 mr-1 text-gray-400" />
                {incident.detection_camera_name || `#${incident.detection_camera ?? '—'}`}
              </p>
            </div>
            <div className="bg-white/5 rounded-lg p-3">
              <p className="text-gray-400 text-xs mb-1">Confianza IA</p>
              <p className="font-medium">{((incident.confidence_score ?? 0) * 100).toFixed(0)}%</p>
            </div>
          </div>

          {incident.threat_objects?.length > 0 && (
            <div className="mt-4 flex flex-wrap gap-2">
              {incident.threat_objects.map((obj, idx) => (
                <span key={idx} className="px-2 py-1 bg-red-500/20 text-red-300 border border-red-500/40 rounded text-xs">
                  {obj.type || obj.class} {obj.score ? `(${Math.round(obj.score * 100)}%)` : ''}
                </span>
              ))}
            </div>
          )}

          {incident.verified_by && (
            <p className="mt-4 text-xs text-gray-400">
              Verificado por: {incident.verified_by}
              {incident.resolution_note && ` — ${incident.resolution_note}`}
            </p>
          )}

          {/* Asignación de caso — responsable auditable del despacho */}
          <div className="mt-4 flex items-center justify-between gap-3 flex-wrap">
            <p className="text-xs text-gray-400">
              {incident.assigned_to
                ? <>Responsable: <span className="text-gray-200">{incident.assigned_to}</span>{incident.assigned_at && ` — desde ${formatTime(incident.assigned_at)}`}</>
                : 'Sin responsable asignado'}
            </p>
            {isOpen && (
              <button onClick={toggleAssign} disabled={assignBusy}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium border transition disabled:opacity-50 ${
                  incident.assigned_to
                    ? 'bg-white/5 text-gray-300 border-white/10 hover:bg-white/10'
                    : 'bg-primary-500/20 text-primary-300 border-primary-500/40 hover:bg-primary-500/30'}`}>
                {incident.assigned_to
                  ? <><UserMinus className="w-3.5 h-3.5" /> Soltar caso</>
                  : <><UserCheck className="w-3.5 h-3.5" /> Tomar caso</>}
              </button>
            )}
          </div>
        </div>

        {/* Cronología unificada: apertura → eventos → rastreo → resolución */}
        <div className="rounded-xl bg-white/5 border border-white/10 backdrop-blur p-4 sm:p-6">
          <h2 className="font-bold text-white mb-3">Cronología</h2>
          <ol className="relative border-l border-white/15 ml-2 space-y-4">
            {[
              incident.opened_at && {
                ts: incident.opened_at, icon: Shield, color: 'text-accent-400',
                label: `Incidente abierto — ${getIncidentTypeLabel(incident.kind)}`,
              },
              ...(incident.events || []).map(ev => ({
                ts: ev.ts, icon: Camera, color: 'text-accent-400',
                label: `Evento ${ev.source} — cámara #${ev.camera_id}`,
              })),
              ...(tracking?.sessions || []).map(s => ({
                ts: s.started_at, icon: Radio, color: 'text-orange-600',
                label: `Rastreo iniciado — sesión #${s.id} (${s.subject_attrs?.class || 'sujeto'})`,
              })),
              incident.resolved_at && {
                ts: incident.resolved_at, icon: CheckCircle, color: 'text-green-600',
                label: `Resolución: ${getStatusLabel(incident.status)}`,
              },
            ].filter(Boolean).sort((a, b) => new Date(a.ts) - new Date(b.ts))
              .map((entry, i) => (
                <li key={i} className="ml-6">
                  <span className="absolute -left-2.5 flex items-center justify-center w-5 h-5 bg-slate-800 rounded-full ring-4 ring-slate-950">
                    <entry.icon className={`w-4 h-4 ${entry.color}`} />
                  </span>
                  <p className="text-sm text-gray-200">{entry.label}</p>
                  <p className="text-xs text-gray-400">{formatTime(entry.ts)}</p>
                </li>
              ))}
          </ol>
        </div>

        {/* Evidencia — los eventos del incidente con su material
            probatorio en la misma vista: snapshots firmados, paquete
            de evidencia y denuncia PDF con folio verificable. */}
        <div className="rounded-xl bg-white/5 border border-white/10 backdrop-blur p-4 sm:p-6">
          <div className="flex flex-wrap gap-3 items-center justify-between mb-3">
            <h2 className="font-bold text-white flex items-center">
              <ImageIcon className="w-5 h-5 mr-2 text-accent-400" />
              Evidencia ({incident.events?.length || 0} eventos)
            </h2>
            <div className="flex flex-wrap gap-2">
              <button onClick={() => setWizardOpen(true)}
                className="flex items-center px-3 py-1.5 text-xs bg-primary-600 hover:bg-primary-700 text-white rounded-lg transition font-medium">
                <Share2 className="w-3.5 h-3.5 mr-1.5" />
                Asistente de entrega
              </button>
              <button onClick={generatePackage} disabled={evBusy === 'pkg'}
                className="flex items-center px-3 py-1.5 text-xs bg-slate-700 hover:bg-slate-800 text-white rounded-lg transition disabled:opacity-50">
                <Package className="w-3.5 h-3.5 mr-1.5" />
                Paquete de evidencia
              </button>
              <button onClick={generateComplaint} disabled={evBusy === 'pdf'}
                className="flex items-center px-3 py-1.5 text-xs bg-accent-600 hover:bg-accent-700 text-white rounded-lg transition disabled:opacity-50">
                <FileDown className="w-3.5 h-3.5 mr-1.5" />
                Denuncia PDF
              </button>
            </div>
          </div>

          {incident.events?.length === 0 && (
            <p className="text-sm text-gray-400">Sin eventos vinculados.</p>
          )}
          <div className="space-y-1.5">
            {(incident.events || []).map(ev => {
              const v = custody[ev.id]
              const failed = v && v !== 'error' && (v.content_integrity === false || v.signature_valid === false || v.chain_ok === false || v.chain_forward_ok === false)
              const intact = v && v !== 'error' && v.tamper_evident
              const ShieldIco = !v ? ShieldQuestion : v === 'error' ? ShieldQuestion : failed ? ShieldAlert : intact ? ShieldCheck : ShieldQuestion
              const shieldCls = !v ? 'text-gray-600' : v === 'error' ? 'text-gray-500' : failed ? 'text-red-400' : intact ? 'text-green-400' : 'text-amber-400'
              const shieldTitle = !v ? 'verificando…' : v === 'error' ? 'verificación no disponible' : failed ? 'INTEGRIDAD COMPROMETIDA' : intact ? 'evidencia íntegra — firma y cadena verificadas' : 'verificación parcial (firma no disponible)'
              return (
              <div key={ev.id} className="border border-white/10 rounded-lg overflow-hidden">
              <div className="flex flex-wrap gap-2 items-center justify-between text-sm px-3 py-2">
                <div className="flex items-center gap-3 min-w-0">
                  <button
                    onClick={() => setCustodyOpen((cur) => (cur === ev.id ? null : ev.id))}
                    className={`shrink-0 ${shieldCls} hover:opacity-80 transition`}
                    title={shieldTitle}
                  >
                    <ShieldIco className="w-4 h-4" />
                  </button>
                  <Camera className="w-4 h-4 text-gray-400 shrink-0" />
                  <span className="text-gray-200">
                    #{ev.id} · {ev.source} · cámara {ev.camera_id}
                  </span>
                  <span className="text-xs text-gray-400">{formatTime(ev.ts)}</span>
                  {ev.media_missing && (
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/40">
                      medio perdido
                    </span>
                  )}
                </div>
                {ev.snapshot_key ? (
                  <button onClick={() => openEvidence(ev.id)} disabled={evBusy === ev.id}
                    className="flex items-center gap-1 text-xs text-accent-400 hover:underline disabled:opacity-50 shrink-0">
                    <ExternalLink className="w-3 h-3" /> Snapshot
                  </button>
                ) : (
                  <span className="text-xs text-gray-400 shrink-0">sin medio</span>
                )}
              </div>
              {custodyOpen === ev.id && v && v !== 'error' && (
                <div className="px-3 py-2 bg-slate-950/60 border-t border-white/10 grid grid-cols-2 md:grid-cols-4 gap-2 text-xs">
                  {[
                    ['Contenido íntegro', v.content_integrity],
                    ['Firma Ed25519', v.signature_valid],
                    ['Cadena (atrás)', v.chain_ok],
                    ['Cadena (adelante)', v.chain_forward_ok],
                  ].map(([label, ok]) => (
                    <div key={label} className="flex items-center gap-1.5">
                      <span className={`w-2 h-2 rounded-full ${ok === true ? 'bg-green-500' : ok === false ? 'bg-red-500' : 'bg-slate-600'}`} />
                      <span className="text-gray-300">{label}</span>
                      <span className="text-gray-500">{ok === true ? 'ok' : ok === false ? 'FALLA' : 'n/a'}</span>
                    </div>
                  ))}
                  <div className="col-span-2 md:col-span-4 text-[10px] text-gray-500 font-mono truncate">
                    chain …{(v.chain_hash || '').slice(-16)} · recalculado en servidor — no confía en hashes almacenados
                  </div>
                </div>
              )}
              {custodyOpen === ev.id && v === 'error' && (
                <div className="px-3 py-2 bg-slate-950/60 border-t border-white/10 text-xs text-gray-500">
                  No se pudo verificar este evento (sin agente asociado o endpoint no disponible).
                </div>
              )}
              </div>
              )
            })}
          </div>

          {pkgLinks && (
            <div className="mt-3 border-t border-white/10 pt-3 space-y-1">
              <p className="text-xs font-medium text-gray-400 flex items-center gap-1">
                <Copy className="w-3 h-3" /> Enlaces firmados (TTL — caducan solos)
              </p>
              {pkgLinks.map(l => (
                <div key={l.delivery_id} className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="text-gray-400 w-36 shrink-0">ev {l.event_id} · {l.kind}</span>
                  <button onClick={() => { navigator.clipboard.writeText(`${apiBase}${l.url}`); toast.success('Enlace copiado') }}
                    className="text-accent-400 hover:underline font-mono truncate flex-1 text-left">
                    {l.url}
                  </button>
                </div>
              ))}
            </div>
          )}

          {/* Traza de enlaces emitidos — quién emitió, descargas y
              revocación (si el enlace se filtró, no hay que esperar
              al TTL: la revocación lo apaga al instante). */}
          {deliveries.length > 0 && (
            <div className="mt-3 border-t border-white/10 pt-3 space-y-1">
              <p className="text-xs font-medium text-gray-400 flex items-center gap-1">
                <LinkIcon className="w-3 h-3" /> Enlaces emitidos ({deliveries.length})
              </p>
              {deliveries.map(d => {
                const expired = new Date(d.expires_at) < new Date()
                return (
                  <div key={d.id} className="flex flex-wrap items-center gap-2 text-xs border border-white/10 rounded px-2 py-1.5">
                    <span className={`font-mono shrink-0 ${d.revoked || expired ? 'text-gray-500 line-through' : 'text-gray-300'}`}>
                      {d.folio?.slice(0, 12)}…
                    </span>
                    <span className="text-gray-400 shrink-0">{d.kind} · ev {d.event_id}</span>
                    <span className="text-gray-500 truncate flex-1">
                      {d.issued_by} · {d.downloads} desc.{d.first_download_at ? ` · primera ${formatTime(d.first_download_at)}` : ''} · vence {formatTime(d.expires_at)}
                    </span>
                    {d.revoked ? (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-red-500/15 text-red-300 border border-red-500/40 shrink-0">revocado</span>
                    ) : expired ? (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-white/10 text-gray-400 border border-white/15 shrink-0">vencido</span>
                    ) : (
                      <button onClick={() => revokeDelivery(d.id)} disabled={delBusy === d.id}
                        title="Revocar antes del TTL — el enlace deja de servir al instante"
                        className="text-[10px] px-1.5 py-0.5 rounded border border-white/15 text-gray-400 hover:text-red-300 hover:border-red-500/40 transition disabled:opacity-50 shrink-0">
                        Revocar
                      </button>
                    )}
                  </div>
                )
              })}
            </div>
          )}
          <p className="text-[10px] text-gray-400 mt-3">
            Cada descarga queda auditada y los enlaces caducan — la cadena de custodia no se rompe al compartir.
          </p>
        </div>

        {/* Tracking por atributos — iniciar + sesiones con estado derivado */}
        {isOpen && !tracking?.sessions?.some(s => s.status === 'active') && (
          <div className="rounded-xl bg-white/5 border border-white/10 backdrop-blur p-4 sm:p-6">
            <h2 className="font-bold text-white mb-1 flex items-center">
              <Crosshair className="w-5 h-5 mr-2 text-orange-600" />
              Rastreo por atributos
            </h2>
            <p className="text-xs text-gray-400 mb-3">
              El motor correlaciona detecciones de la misma clase en cámaras
              federadas cercanas (zona alcanzable + dirección). Sin biometría.
            </p>
            <div className="flex flex-wrap items-end gap-2">
              <label className="text-xs text-gray-400">
                Clase
                <select
                  value={trackForm.class}
                  onChange={(e) => setTrackForm({ ...trackForm, class: e.target.value })}
                  className="block mt-1 border border-white/15 bg-slate-800 text-white rounded px-2 py-1.5 text-sm"
                >
                  <option value="person">Persona</option>
                  <option value="vehicle">Vehículo</option>
                  <option value="motorcycle">Moto</option>
                  <option value="bicycle">Bicicleta</option>
                </select>
              </label>
              <label className="text-xs text-gray-400">
                Color (opcional)
                <input
                  value={trackForm.color}
                  onChange={(e) => setTrackForm({ ...trackForm, color: e.target.value })}
                  placeholder="rojo, oscuro…"
                  className="block mt-1 border border-white/15 bg-white/5 text-white rounded px-2 py-1.5 text-sm w-32"
                  maxLength={40}
                />
              </label>
              <label className="text-xs text-gray-400">
                Dirección (opcional)
                <input
                  value={trackForm.direction}
                  onChange={(e) => setTrackForm({ ...trackForm, direction: e.target.value })}
                  placeholder="hacia Av. Central"
                  className="block mt-1 border border-white/15 bg-white/5 text-white rounded px-2 py-1.5 text-sm w-40"
                  maxLength={80}
                />
              </label>
              <button
                onClick={startTracking}
                disabled={trackingBusy}
                className="px-4 py-1.5 bg-orange-600 hover:bg-orange-700 text-white text-sm rounded-lg transition disabled:opacity-50"
              >
                Iniciar rastreo
              </button>
            </div>
          </div>
        )}

        {tracking?.sessions?.length > 0 && (
          <div className="rounded-xl bg-white/5 border border-white/10 backdrop-blur p-4 sm:p-6">
            <h2 className="font-bold text-white mb-3">Sesiones de rastreo</h2>
            <div className="space-y-3">
              {tracking.sessions.map((s) => (
                <div key={s.id} className="text-sm border border-white/10 rounded-lg p-3">
                  <div className="flex items-center justify-between">
                    <div>
                      <span className="font-medium">Sesión #{s.id}</span>
                      <span className={`ml-2 text-xs px-2 py-0.5 rounded ${
                        s.status === 'active' ? 'bg-orange-500/20 text-orange-300 border border-orange-500/40'
                        : s.status === 'resolved' ? 'bg-green-500/20 text-green-300 border border-green-500/40'
                        : 'bg-white/10 text-gray-300 border border-white/15'
                      }`}>{s.status}</span>
                    </div>
                    <span className="text-gray-400 text-xs">{formatTime(s.started_at)}</span>
                  </div>
                  <p className="text-xs text-gray-400 mt-1">
                    {s.subject_attrs?.class}
                    {s.subject_attrs?.color ? ` · ${s.subject_attrs.color}` : ''}
                    {s.mode ? ` · ${MODE_LABELS[s.mode] || s.mode}` : ''}
                    {' · '}{s.points?.length || 0} puntos
                  </p>
                  {s.status === 'active' && (
                    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-gray-400">
                      {s.speed_mps != null && (
                        <span className="flex items-center gap-1">
                          <Gauge className="w-3.5 h-3.5" />
                          {(s.speed_mps * 3.6).toFixed(1)} km/h
                        </span>
                      )}
                      {s.reachable_radius_m != null && (
                        <span>radio ~{s.reachable_radius_m} m</span>
                      )}
                      {(s.suggested_cams || []).length > 0 && (
                        <span className="text-amber-400">
                          handoff → {s.suggested_cams.length} cámara(s)
                        </span>
                      )}
                      {(s.candidates || []).length > 0 && (
                        <span className="text-gray-400">
                          {s.candidates.length} candidatos sub-umbral
                        </span>
                      )}
                      {s.last_seen_at && (
                        <span>visto {formatTime(s.last_seen_at)}</span>
                      )}
                    </div>
                  )}
                  {s.status === 'active' && (
                    <div className="mt-3 flex flex-wrap gap-2">
                      <button
                        onClick={() => closeSession(s.id, 'lost')}
                        disabled={trackingBusy}
                        className="px-3 py-1.5 text-xs bg-gray-600 hover:bg-gray-700 text-white rounded transition disabled:opacity-50"
                      >
                        Marcar perdido
                      </button>
                      <button
                        onClick={() => closeSession(s.id, 'resolved')}
                        disabled={trackingBusy}
                        className="px-3 py-1.5 text-xs bg-green-600 hover:bg-green-700 text-white rounded transition disabled:opacity-50"
                      >
                        Resuelto (captura)
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Incidentes cercanos — contexto de zona para el operador:
            ¿el mismo sujeto? ¿patrón de robos en el sector? */}
        {nearbyIncidents.length > 0 && (
          <div className="rounded-xl bg-white/5 border border-white/10 backdrop-blur p-4 sm:p-6">
            <h2 className="font-bold text-white mb-3 flex items-center">
              <MapPin className="w-5 h-5 mr-2 text-accent-400" />
              Incidentes cercanos (2 km)
            </h2>
            <div className="space-y-2">
              {nearbyIncidents.map(i => (
                <button key={i.id} onClick={() => navigate(`/incidents/${i.id}`)}
                  className="w-full flex flex-wrap gap-2 items-center justify-between text-sm border border-white/10 rounded-lg p-3 hover:bg-white/5 transition text-left">
                  <div className="min-w-0">
                    <span className="font-medium">{getIncidentTypeLabel(i.kind)} #{i.id}</span>
                    {i.district_name && <span className="text-gray-400 ml-2 text-xs">{i.district_name}</span>}
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className={`text-[10px] px-1.5 py-0.5 rounded ${
                      i.status === 'open' || i.status === 'tracking'
                        ? 'bg-red-500/20 text-red-300'
                        : 'bg-white/10 text-gray-400'}`}>
                      {getStatusLabel(i.status)}
                    </span>
                    <span className="text-gray-400 text-xs">{formatTime(i.opened_at)}</span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Unidades cercanas — staff */}
        {nearby.length > 0 && (
          <div className="rounded-xl bg-white/5 border border-white/10 backdrop-blur p-4 sm:p-6">
            <h2 className="font-bold text-white mb-3 flex items-center">
              <Navigation className="w-5 h-5 mr-2 text-accent-400" />
              Unidades cercanas
            </h2>
            <div className="space-y-2">
              {nearby.slice(0, 5).map(a => (
                <div key={a.id} className="flex flex-wrap gap-2 items-center justify-between text-sm border border-white/10 rounded-lg p-3">
                  <div>
                    <span className="font-medium">{a.name}</span>
                    <span className="text-gray-400 ml-2 capitalize">{a.kind}</span>
                  </div>
                  <span className="text-gray-400 font-mono text-xs">
                    {a.distance_m < 1000 ? `${a.distance_m} m` : `${(a.distance_m / 1000).toFixed(1)} km`}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Acciones staff */}
        {isOpen && (
          <div className="rounded-xl bg-white/5 border border-white/10 backdrop-blur p-4 sm:p-6">
            <h2 className="font-bold text-white mb-3">Resolución</h2>
            <textarea
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Nota de resolución (opcional)"
              className="w-full border border-white/15 bg-white/5 text-white rounded-lg p-2 text-sm mb-3 placeholder:text-gray-500"
              rows={2}
              maxLength={1000}
            />
            <div className="flex flex-wrap gap-3">
              <button
                onClick={() => resolve('resolved')}
                disabled={resolving}
                className="flex items-center px-4 py-2 bg-green-600 hover:bg-green-700 text-white rounded-lg transition disabled:opacity-50"
              >
                <CheckCircle className="w-4 h-4 mr-2" />
                Resolver
              </button>
              <button
                onClick={() => resolve('false_positive')}
                disabled={resolving}
                className="flex items-center px-4 py-2 bg-gray-600 hover:bg-gray-700 text-white rounded-lg transition disabled:opacity-50"
              >
                <XCircle className="w-4 h-4 mr-2" />
                Falso positivo
              </button>
            </div>
          </div>
        )}
      </div>

      <EntregaWizard
        open={wizardOpen}
        onClose={() => setWizardOpen(false)}
        apiBase={apiBase}
        onComplaint={generateComplaint}
        onPackage={generatePackage}
        pkgLinks={pkgLinks}
      />
    </div>
  )
}
