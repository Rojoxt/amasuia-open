import { useEffect, useState } from 'react'
import { HardDrive, ShieldCheck, Gauge } from 'lucide-react'
import toast from 'react-hot-toast'

import IntranetNavbar from '../components/IntranetNavbar'
import Spinner from '../components/Spinner'
import EmptyState from '../components/EmptyState'
import { vigilanciaAPI } from '../services/api'

function fmtBytes(b) {
  if (b == null) return '—'
  if (b >= 1e9) return `${(b / 1e9).toFixed(2)} GB`
  if (b >= 1e6) return `${(b / 1e6).toFixed(1)} MB`
  return `${(b / 1e3).toFixed(0)} KB`
}

function ago(iso) {
  if (!iso) return 'nunca'
  const m = Math.floor((Date.now() - new Date(iso)) / 60000)
  if (m < 2) return 'ahora'
  if (m < 60) return `hace ${m}min`
  const h = Math.floor(m / 60)
  if (h < 24) return `hace ${h}h`
  return `hace ${Math.floor(h / 24)}d`
}

function AgentCard({ agent }) {
  const offline = !agent.last_seen_at || Date.now() - new Date(agent.last_seen_at) > 10 * 60000
  return (
    <div className={`glass rounded-2xl border p-4 ${agent.healthy ? 'border-white/10' : 'border-amber-500/30'}`}>
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <HardDrive className="w-4 h-4 text-primary-300" />
          <span className="font-semibold">Agente #{agent.agent_id}</span>
          <span className="text-xs text-gray-400">sitio {agent.site_id} · {agent.kind}</span>
        </div>
        <span className={`text-xs px-2 py-0.5 rounded-full ${
          agent.healthy ? 'bg-emerald-500/20 text-emerald-300' : 'bg-amber-500/20 text-amber-300'
        }`}>
          {agent.healthy ? 'saludable' : `${agent.issues.length} issue(s)`}
        </span>
      </div>
      <p className="text-xs text-gray-400 mb-2">
        {agent.cameras} cámaras · último heartbeat {ago(agent.last_seen_at)}
        {offline && <span className="text-red-300"> — posible offline</span>}
      </p>
      {agent.issues.map((iss, i) => (
        <div key={i} className="mt-2 rounded-lg bg-white/5 border border-white/10 p-3">
          <p className="text-sm font-medium text-amber-200">{iss.kind}</p>
          <p className="text-xs text-gray-300 mt-0.5">{iss.detail}</p>
          <p className="text-xs text-gray-500 mt-1">→ {iss.remediation}</p>
        </div>
      ))}
    </div>
  )
}

export default function Flota() {
  const [tab, setTab] = useState('salud')
  const [fleet, setFleet] = useState(null)
  const [usage, setUsage] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([
      vigilanciaAPI.getFleet().catch(() => ({ data: [] })),
      vigilanciaAPI.getUsage().catch(() => ({ data: [] })),
    ])
      .then(([f, u]) => { setFleet(f.data); setUsage(u.data) })
      .catch(() => toast.error('No se pudo cargar la flota'))
      .finally(() => setLoading(false))
  }, [])

  const healthyCount = (fleet || []).filter(a => a.healthy).length

  return (
    <div className="min-h-screen bg-linear-to-br from-slate-950 via-slate-900 to-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-5xl mx-auto px-4 pt-32 pb-20">
        <h1 className="text-3xl font-bold mb-2 flex items-center gap-3">
          <Gauge className="w-7 h-7 text-primary-400" /> Flota
        </h1>
        {fleet && (
          <p className="text-sm text-gray-400 mb-6">
            {healthyCount}/{fleet.length} agentes saludables — watchdog de edges y medición de uso por cámara.
          </p>
        )}
        <div className="flex gap-2 mb-6">
          {['salud', 'uso'].map(t => (
            <button key={t} onClick={() => setTab(t)}
              className={`px-4 py-1.5 rounded-full text-sm ${tab === t ? 'bg-primary-500/40 text-primary-100' : 'bg-white/5 text-gray-400 hover:bg-white/10'}`}>
              {t === 'salud' ? 'Salud' : 'Uso medido'}
            </button>
          ))}
        </div>
        {loading ? (
          <Spinner className="py-10" />
        ) : tab === 'salud' ? (
          !fleet?.length ? (
            <EmptyState icon={HardDrive} title="Sin agentes" hint="No hay edges registrados en tu ámbito." />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {[...fleet].sort((a, b) => a.healthy - b.healthy).map(a => <AgentCard key={a.agent_id} agent={a} />)}
            </div>
          )
        ) : !usage?.length ? (
          <EmptyState icon={Gauge} title="Sin medición" hint="El conteo arranca con los primeros eventos ingeridos." />
        ) : (
          <div className="glass rounded-2xl border border-white/10 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-gray-400 border-b border-white/10">
                  <th className="px-4 py-3">Cámara</th>
                  <th className="px-4 py-3">Hoy</th>
                  <th className="px-4 py-3">Eventos hoy</th>
                  <th className="px-4 py-3">Acumulado</th>
                  <th className="px-4 py-3">Est. GB/mes</th>
                </tr>
              </thead>
              <tbody>
                {[...usage].sort((a, b) => b.bytes_today - a.bytes_today).map(u => (
                  <tr key={u.camera_id} className="border-b border-white/5 last:border-0">
                    <td className="px-4 py-2.5">{u.name} <span className="text-xs text-gray-500">#{u.camera_id}</span></td>
                    <td className="px-4 py-2.5 font-mono">{fmtBytes(u.bytes_today)}</td>
                    <td className="px-4 py-2.5 font-mono">{u.events_today}</td>
                    <td className="px-4 py-2.5 font-mono text-gray-400">{fmtBytes(u.bytes_total)} · {u.events_total} ev</td>
                    <td className="px-4 py-2.5 font-mono">{u.gb_month_est}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {tab === 'salud' && fleet?.length > 0 && (
          <p className="mt-6 text-xs text-gray-500 flex items-center gap-2">
            <ShieldCheck className="w-3.5 h-3.5" />
            La remediación remota no es posible (el edge es outbound-only) — cada issue incluye su guía física.
          </p>
        )}
      </div>
    </div>
  )
}
