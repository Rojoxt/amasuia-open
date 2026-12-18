import { useEffect, useState } from 'react'
import { Landmark, MapPin, RefreshCw, ShieldCheck, AlertCircle } from 'lucide-react'
import toast from 'react-hot-toast'
import { vigilanciaAPI } from '../services/api'
import { formatTime, getIncidentTypeLabel, getStatusLabel, getSeverityColor } from '../lib/utils'
import IntranetNavbar from '../components/IntranetNavbar'
import DistrictPicker from '../components/DistrictPicker'
import Spinner from '../components/Spinner'
import EmptyState from '../components/EmptyState'

const SEV_LABEL = { low: 'baja', med: 'media', high: 'alta', critical: 'crítica' }

// Feed municipal federado (R25): el distrito solo fluye si tiene
// convenio activo, y solo de sitios con doble opt-in (flag +
// timestamp de consentimiento). La autoridad elige su distrito
// desde su propia jurisdicción; plataforma elige cualquiera.
export default function Municipal() {
  const [scope, setScope] = useState(null)
  const [district, setDistrict] = useState(null) // {code,label} | {code,name}
  const [feed, setFeed] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    vigilanciaAPI.getMyScope()
      .then(r => {
        setScope(r.data)
        if (r.data.districts?.length === 1) {
          setDistrict(r.data.districts[0])
        }
      })
      .catch(() => toast.error('No se pudo cargar tu jurisdicción'))
  }, [])

  const loadFeed = async (code) => {
    setLoading(true)
    setError(null)
    try {
      const { data } = await vigilanciaAPI.getMunicipalFeed(code)
      setFeed(data)
    } catch (e) {
      setFeed(null)
      setError(e.response?.data?.detail || 'No se pudo cargar el feed')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (district?.code) loadFeed(district.code)
  }, [district?.code])

  const canPick = scope && !scope.restricted // plataforma: cualquier distrito

  return (
    <div className="min-h-screen bg-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-3xl mx-auto pt-24 p-4 space-y-4">
        <div className="flex items-center justify-between flex-wrap gap-3">
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <Landmark className="w-6 h-6 text-primary-400" />
            Feed municipal
          </h1>
          {district?.code && (
            <button onClick={() => loadFeed(district.code)}
              className="p-2 text-gray-400 hover:text-white transition" title="Actualizar">
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            </button>
          )}
        </div>

        <p className="text-sm text-gray-400">
          Incidentes de sitios con opt-in municipal en distritos con convenio
          activo — la federación respetando consentimiento.
        </p>

        {/* Selector de distrito según el tipo de actor */}
        {scope === null ? (
          <Spinner size="sm" className="py-2" label="Cargando jurisdicción" />
        ) : canPick ? (
          <div className="glass rounded-xl p-4 border border-white/10">
            <p className="text-xs text-gray-400 mb-2">Distrito (cualquiera — acceso de plataforma)</p>
            <DistrictPicker value={district ? { code: district.code, label: district.name || district.label } : null}
              onChange={d => setDistrict({ code: d.code, name: d.label })} />
          </div>
        ) : scope.districts.length === 0 ? (
          <div className="glass rounded-xl p-4 border border-amber-500/30 text-sm text-amber-300 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            Tu cuenta no tiene distritos asignados — pide la jurisdicción al administrador.
          </div>
        ) : (
          <div className="flex gap-2 flex-wrap">
            {scope.districts.map(d => (
              <button key={d.code}
                onClick={() => setDistrict(d)}
                className={`px-3 py-2 rounded-lg border text-sm transition flex items-center gap-1.5 ${
                  district?.code === d.code
                    ? 'border-primary-500 bg-primary-500/15 text-primary-200'
                    : 'border-white/10 bg-white/5 text-gray-300 hover:border-white/25'}`}>
                <MapPin className="w-3.5 h-3.5" /> {d.name || d.code}
              </button>
            ))}
          </div>
        )}

        {error && (
          <div className="glass rounded-xl p-4 border border-amber-500/30 text-sm text-amber-300 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" /> {error}
          </div>
        )}

        {feed && (
          <>
            {/* Stats federadas — solo si el convenio las incluye */}
            {feed.stats && (
              <div className="glass rounded-xl p-4 border border-white/10">
                <p className="text-xs text-gray-400 mb-2 flex items-center gap-1.5">
                  <ShieldCheck className="w-3.5 h-3.5 text-green-400" />
                  Convenio #{feed.agreement_id} — {feed.stats.total} incidentes
                </p>
                <div className="flex gap-4 flex-wrap text-xs">
                  {Object.entries(feed.stats.by_status || {}).map(([k, v]) => (
                    <span key={k} className="text-gray-300">{getStatusLabel(k)}: <b className="text-white">{v}</b></span>
                  ))}
                  {Object.entries(feed.stats.by_severity || {}).filter(([, v]) => v > 0).map(([k, v]) => (
                    <span key={k} className="text-gray-400">{SEV_LABEL[k] || k}: {v}</span>
                  ))}
                </div>
              </div>
            )}

            <div className="space-y-2">
              {feed.incidents.length === 0 && (
                <EmptyState
                  icon={ShieldCheck}
                  title="Sin incidentes federados"
                  hint="Cuando sitios con opt-in municipal reporten algo en este distrito, aparecerá aquí."
                  className="p-8"
                />
              )}
            {/* Grupos federados: incidentes de casas vecinas que son
                probablemente el mismo hecho físico (federated_group) */}
            {(() => {
              const sizes = {}
              feed.incidents.forEach(i => {
                if (i.federated_group) {
                  sizes[i.federated_group] = (sizes[i.federated_group] || 0) + 1
                }
              })
              return feed.incidents.map(i => {
                const groupSize = i.federated_group ? sizes[i.federated_group] : 0
                return (
                <div key={i.id}
                  className={`glass rounded-xl p-3 border flex items-center justify-between gap-3 ${
                    groupSize > 1 ? 'border-accent-500/40' : 'border-white/10'}`}>
                  <div className="min-w-0">
                    <span className="font-medium text-sm">
                      {getIncidentTypeLabel(i.kind)} #{i.id}
                      {groupSize > 1 && (
                        <span className="ml-2 text-[10px] px-1.5 py-0.5 rounded bg-accent-500/20 text-accent-300 align-middle"
                          title="Incidentes correlacionados entre casas vecinas — probablemente el mismo hecho">
                          correlacionado ×{groupSize}
                        </span>
                      )}
                    </span>
                    <p className="text-xs text-gray-500 mt-0.5">
                      {formatTime(i.opened_at)}
                      {i.site_name ? ` · ${i.site_name}` : ''}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className={`text-[10px] px-1.5 py-0.5 rounded ${getSeverityColor(i.severity)}`}>
                      {i.severity}
                    </span>
                    <span className={`text-[10px] px-1.5 py-0.5 rounded ${
                      i.status === 'open' || i.status === 'tracking'
                        ? 'bg-red-500/20 text-red-300'
                        : 'bg-white/10 text-gray-400'}`}>
                      {getStatusLabel(i.status)}
                    </span>
                  </div>
                </div>
                )
              })
            })()}
            </div>
          </>
        )}
      </div>
    </div>
  )
}
