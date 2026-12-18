import { useEffect, useState } from 'react'
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts'
import { TrendingUp, ShieldAlert, UserX, RefreshCw } from 'lucide-react'
import { vigilanciaAPI } from '../services/api'

const HOURS_OPTIONS = [
  { v: 24, label: '24 h' },
  { v: 168, label: '7 d' },
  { v: 720, label: '30 d' },
]

// Tendencias del scope municipal sobre incident_stats_hourly:
// serie horaria, top distritos (con nombre UBIGEO), top tipos y
// alertas operativas (SLA vencido, incidentes sin asignar).
export default function TrendsPanel() {
  const [hours, setHours] = useState(24)
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)

  const load = async (h = hours) => {
    setLoading(true)
    try {
      const { data: d } = await vigilanciaAPI.getDashboardTrends(h)
      setData(d)
    } catch {
      setData(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load(hours) }, [hours]) // eslint-disable-line react-hooks/exhaustive-deps

  const series = (data?.series || []).map(p => ({
    hour: new Date(p.hour).toLocaleTimeString('es-PE', { hour: '2-digit', minute: '2-digit' }),
    count: p.count,
  }))

  return (
    <div className="h-full overflow-y-auto custom-scrollbar p-3 space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-white flex items-center gap-1.5">
          <TrendingUp className="w-4 h-4 text-primary-400" /> Tendencias
        </h3>
        <div className="flex items-center gap-1">
          {HOURS_OPTIONS.map(o => (
            <button key={o.v} onClick={() => setHours(o.v)}
              className={`px-2 py-1 rounded text-[11px] transition ${
                hours === o.v
                  ? 'bg-primary-500/30 text-primary-200'
                  : 'text-gray-400 hover:bg-white/5'}`}>
              {o.label}
            </button>
          ))}
          <button onClick={() => load()} className="p-1 text-gray-400 hover:text-white" title="Actualizar">
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {(data?.sla_breached_active > 0 || data?.unassigned_active > 0) && (
        <div className="flex gap-2 flex-wrap">
          {data.sla_breached_active > 0 && (
            <span className="inline-flex items-center gap-1 px-2 py-1 rounded bg-red-500/15 text-red-300 text-[11px]">
              <ShieldAlert className="w-3 h-3" /> {data.sla_breached_active} SLA vencido
            </span>
          )}
          {data.unassigned_active > 0 && (
            <span className="inline-flex items-center gap-1 px-2 py-1 rounded bg-amber-500/15 text-amber-300 text-[11px]">
              <UserX className="w-3 h-3" /> {data.unassigned_active} sin asignar
            </span>
          )}
        </div>
      )}

      <div>
        <p className="text-[11px] text-gray-400 mb-1">Incidentes por hora</p>
        {series.length === 0 && !loading ? (
          <p className="text-xs text-gray-500 py-6 text-center">Sin datos en el período — el agregador corre cada intervalo</p>
        ) : (
          <div className="h-36">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={series} margin={{ top: 4, right: 4, left: -26, bottom: 0 }}>
                <XAxis dataKey="hour" tick={{ fontSize: 9, fill: '#9ca3af' }} interval="preserveStartEnd" />
                <YAxis tick={{ fontSize: 9, fill: '#9ca3af' }} allowDecimals={false} />
                <Tooltip
                  contentStyle={{ background: 'var(--color-surface)', border: '1px solid rgba(255,255,255,.1)', fontSize: 11 }}
                  labelStyle={{ color: '#e5e7eb' }}
                />
                <Area type="monotone" dataKey="count" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.15} name="incidentes" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {data?.top_districts?.length > 0 && (
        <div>
          <p className="text-[11px] text-gray-400 mb-1.5">Top distritos</p>
          <ul className="space-y-1">
            {data.top_districts.map(d => (
              <li key={d.district_code} className="flex items-center justify-between text-xs">
                <span className="text-gray-200 truncate">{d.district_name || `Distrito ${d.district_code}`}</span>
                <span className="text-primary-300 font-medium ml-2">{d.count}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {data?.top_kinds?.length > 0 && (
        <div>
          <p className="text-[11px] text-gray-400 mb-1.5">Top tipos</p>
          <ul className="space-y-1">
            {data.top_kinds.map(k => (
              <li key={k.kind} className="flex items-center justify-between text-xs">
                <span className="text-gray-200 truncate">{k.kind}</span>
                <span className="text-gray-400 font-medium ml-2">{k.count}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
