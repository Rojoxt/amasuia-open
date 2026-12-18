import { useState, useEffect } from 'react'
import { Activity, Wifi, WifiOff, AlertTriangle, Wrench } from 'lucide-react'
import { vigilanciaAPI } from '../services/api'

// Salud de la flota edge (GET /staff/fleet/) — el watchdog ya
// diagnostica por agente (offline, cámara muda, disco lleno, load
// alto) y adjunta la remediación sugerida; aquí solo se muestra.
const STATUS_CONFIG = {
  online: { icon: Wifi, color: 'text-green-400', bg: 'bg-green-500/15', label: 'Online' },
  offline: { icon: WifiOff, color: 'text-gray-400', bg: 'bg-white/10', label: 'Offline' },
  degraded: { icon: AlertTriangle, color: 'text-amber-400', bg: 'bg-amber-500/15', label: 'Degradado' },
  provisioning: { icon: Activity, color: 'text-accent-400', bg: 'bg-accent-500/15', label: 'Provisionando' },
}

export default function EdgeHealth() {
  const [agents, setAgents] = useState([])
  const [expanded, setExpanded] = useState(false)

  useEffect(() => {
    load()
    const interval = setInterval(load, 30000)
    return () => clearInterval(interval)
  }, [])

  const load = async () => {
    try {
      // /fleet/ (issues+remediación); cae a /agents/ si falta el permiso
      const res = await vigilanciaAPI.getFleet().catch(() => vigilanciaAPI.getAgents())
      setAgents(res.data || [])
    } catch {
      // Silencioso — panel no crítico
    }
  }

  const counts = agents.reduce((acc, a) => {
    acc[a.status] = (acc[a.status] || 0) + 1
    return acc
  }, {})
  const issueCount = agents.reduce((n, a) => n + (a.issues?.length || 0), 0)

  if (agents.length === 0) return null

  return (
    <div className="bg-slate-900/90 backdrop-blur rounded-lg shadow-lg border border-white/10 p-3">
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center justify-between text-sm"
      >
        <span className="font-semibold text-gray-200 flex items-center gap-2">
          <Activity className="w-4 h-4" />
          Edge Agents
          {issueCount > 0 && (
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/40">
              {issueCount} issue{issueCount > 1 ? 's' : ''}
            </span>
          )}
        </span>
        <span className="text-xs text-gray-300">
          {counts.online || 0} online
          {(counts.offline || 0) > 0 && ` · ${counts.offline} offline`}
          {(counts.degraded || 0) > 0 && ` · ${counts.degraded} degradado`}
        </span>
      </button>

      {expanded && (
        <div className="mt-2 space-y-1.5 max-h-64 overflow-y-auto custom-scrollbar">
          {agents.map((a) => {
            const cfg = STATUS_CONFIG[a.status] || STATUS_CONFIG.provisioning
            const Icon = cfg.icon
            return (
              <div key={a.agent_id ?? a.id} className={`p-1.5 rounded ${cfg.bg}`}>
                <div className="flex items-center gap-2">
                  <Icon className={`w-3.5 h-3.5 ${cfg.color}`} />
                  <span className="text-xs text-gray-200 flex-1 truncate">
                    {a.kind} #{a.agent_id ?? a.id} {a.model && `· ${a.model}`}
                    {a.cameras != null && ` · ${a.cameras} cam`}
                  </span>
                  <span className={`text-xs font-medium ${cfg.color}`}>{cfg.label}</span>
                </div>
                {(a.issues || []).map((iss, i) => (
                  <div key={i} className="mt-1 ml-5 text-[10px] text-amber-300/90">
                    <p>{iss.detail}</p>
                    {iss.remediation && (
                      <p className="text-gray-400 flex items-start gap-1 mt-0.5">
                        <Wrench className="w-3 h-3 shrink-0 mt-px" /> {iss.remediation}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
