import { ListChecks, CheckCircle2 } from 'lucide-react'

// Checklist de puesta en marcha — el usuario ve de un vistazo qué
// falta para que su sistema esté operativo. Se oculta al completarse.
export default function SetupChecklist({ site, cameras, agents, usage, alerts }) {
  const edgeOnline = agents.some(a =>
    a.last_seen_at && (Date.now() - new Date(a.last_seen_at)) < 5 * 60000)
  const steps = [
    { ok: !!site, label: 'Sitio registrado' },
    { ok: edgeOnline, label: 'Edge conectado' },
    { ok: cameras.length > 0, label: 'Cámara registrada' },
    { ok: usage.some(u => u.events_total > 0), label: 'Primer evento recibido' },
    { ok: alerts.length > 0, label: 'Primera alerta' },
  ]
  const done = steps.filter(s => s.ok).length
  if (done === steps.length) return null
  return (
    <div className="glass rounded-2xl p-5 border border-primary-500/30">
      <h2 className="font-semibold mb-3 flex items-center gap-2">
        <ListChecks className="w-5 h-5 text-primary-400" />
        Puesta en marcha — {done}/{steps.length}
      </h2>
      <div className="flex flex-col gap-1.5">
        {steps.map(s => (
          <div key={s.label} className={`flex items-center gap-2 text-xs rounded-lg px-3 py-2 border ${
            s.ok ? 'border-green-500/30 bg-green-500/10 text-green-300'
                 : 'border-white/10 text-gray-400'}`}>
            {s.ok ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <span className="w-4 h-4 rounded-full border border-gray-600 shrink-0" />}
            {s.label}
          </div>
        ))}
      </div>
    </div>
  )
}
