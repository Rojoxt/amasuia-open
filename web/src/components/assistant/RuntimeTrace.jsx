import { useState } from 'react'
import { CheckCircle2, ChevronDown, Clock3, ShieldQuestion, Wrench, XCircle } from 'lucide-react'
import { normalizeRuntimeTrace } from '../../lib/runtimeTrace'

// Traza verificada por backend de un turno del asistente: estados e
// identificadores de herramientas y aprobaciones HITL. Nada de esto
// proviene del texto libre del modelo — son los resultados sanitizados
// que el API persistió tras ejecutar cada herramienta.

const DECISION_STYLE = {
  pending: 'bg-amber-950/70 text-amber-300 border-amber-700/50',
  approved: 'bg-emerald-950/70 text-emerald-300 border-emerald-700/50',
  denied: 'bg-red-950/70 text-red-300 border-red-700/50',
  timeout: 'bg-zinc-800 text-zinc-400 border-zinc-600/50',
}

function ApprovalRow({ ap }) {
  const style = DECISION_STYLE[ap.decision] || DECISION_STYLE.timeout
  const Icon = ap.pending ? Clock3 : ap.decision === 'approved' ? CheckCircle2 : XCircle
  return (
    <div className={`rounded-lg border px-2 py-1.5 ${style}`}>
      <div className="flex items-center gap-1.5 text-[11px] font-medium">
        <Icon className="w-3 h-3 shrink-0" />
        <span>{ap.decisionLabel}: {ap.action}</span>
      </div>
      {ap.pending && (
        <div className="text-[10px] mt-0.5 opacity-90">
          Tu aprobación es necesaria para ejecutar esta acción.
        </div>
      )}
      {ap.reason && <div className="text-[10px] mt-0.5 opacity-80">{ap.reason}</div>}
    </div>
  )
}

function ToolRow({ tool }) {
  return (
    <div className="rounded-lg border border-zinc-700/60 bg-canvas/60 px-2 py-1.5">
      <div className="flex items-center gap-1.5 text-[11px] text-zinc-200">
        {tool.verified ? (
          <CheckCircle2 className="w-3 h-3 text-emerald-400 shrink-0" />
        ) : (
          <Wrench className="w-3 h-3 text-zinc-400 shrink-0" />
        )}
        <span>{tool.label}</span>
        {tool.verified && (
          <span className="text-[9px] uppercase tracking-wide text-emerald-400 font-semibold">
            confirmado
          </span>
        )}
      </div>
      {tool.refs.length > 0 && (
        <div className="flex flex-wrap gap-1 mt-1">
          {tool.refs.map((r) => (
            <span
              key={`${r.kind}-${r.id}`}
              className="text-[10px] px-1.5 py-0.5 rounded bg-zinc-800 text-zinc-300 font-mono"
              title={`${r.label} verificada por el backend`}
            >
              {r.label} {r.id}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

export default function RuntimeTrace({ meta }) {
  const [open, setOpen] = useState(false)
  const trace = normalizeRuntimeTrace(meta)
  if (!trace) return null
  const rows = trace.toolCalls.length + trace.approvals.length
  if (!rows) return null
  const verifiedCount = trace.toolCalls.filter((t) => t.verified).length

  return (
    <div className="mt-2 pt-1.5 border-t border-zinc-700/60">
      <button
        onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-1 text-[10px] text-zinc-400 hover:text-primary-300 transition"
      >
        <ShieldQuestion className="w-3 h-3" />
        {verifiedCount > 0
          ? `${verifiedCount} acción${verifiedCount === 1 ? '' : 'es'} confirmada${verifiedCount === 1 ? '' : 's'} por el backend`
          : `${rows} acción${rows === 1 ? '' : 'es'} del asistente`}
        <ChevronDown className={`w-3 h-3 transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <div className="mt-1.5 space-y-1">
          {trace.toolCalls.map((t, i) => (
            <ToolRow key={`${t.name}-${i}`} tool={t} />
          ))}
          {trace.approvals.map((ap) => (
            <ApprovalRow key={ap.approvalId || ap.action} ap={ap} />
          ))}
        </div>
      )}
    </div>
  )
}
