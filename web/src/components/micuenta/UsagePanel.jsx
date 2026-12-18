import { Gauge } from 'lucide-react'

// Uso real por cámara (T48) — bytes/eventos medidos por el edge,
// no estimados. Se oculta cuando no hay nada medido aún.
//
// Para qué sirve: dimensionar. El total proyectado al mes dice si tu
// plan de internet aguanta la subida de video y cuánto disco necesita
// el edge para retener el histórico — por eso el resumen global va
// primero y el detalle por cámara después.
export default function UsagePanel({ usage }) {
  const reporters = usage.filter(u => u.events_total > 0 || u.bytes_total > 0)
  if (reporters.length === 0) return null

  const total = reporters.reduce((acc, u) => ({
    events_today: acc.events_today + u.events_today,
    bytes_today: acc.bytes_today + u.bytes_today,
    events_total: acc.events_total + u.events_total,
    bytes_total: acc.bytes_total + u.bytes_total,
    gb_month_est: acc.gb_month_est + (u.gb_month_est || 0),
  }), { events_today: 0, bytes_today: 0, events_total: 0, bytes_total: 0, gb_month_est: 0 })

  const fmtMb = (b) => b >= 1e9 ? `${(b / 1e9).toFixed(2)} GB` : `${(b / 1e6).toFixed(1)} MB`

  return (
    <div className="glass rounded-2xl p-6 border border-white/10">
      <h2 className="text-xl font-semibold mb-1 flex items-center gap-2">
        <Gauge className="w-5 h-5 text-primary-400" /> Uso de tu red
      </h2>
      <p className="text-xs text-gray-500 mb-4">
        Cuánto sube tu red de cámaras a la nube — sirve para saber si tu plan de
        internet aguanta y cuánto disco necesita el edge. Datos medidos por el
        edge, la proyección mensual se afina con más historia.
      </p>

      {/* Resumen global — la cifra que importa de un vistazo */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 mb-4">
        <div className="rounded-lg p-3 bg-primary-500/10 border border-primary-500/30">
          <p className="text-lg font-bold text-primary-300">{reporters.length}</p>
          <p className="text-[11px] text-gray-400">cámaras reportando</p>
        </div>
        <div className="rounded-lg p-3 bg-white/5 border border-white/10">
          <p className="text-lg font-bold">{total.events_today}</p>
          <p className="text-[11px] text-gray-400">eventos hoy · {fmtMb(total.bytes_today)}</p>
        </div>
        <div className="rounded-lg p-3 bg-white/5 border border-white/10">
          <p className="text-lg font-bold">{total.events_total}</p>
          <p className="text-[11px] text-gray-400">eventos totales · {fmtMb(total.bytes_total)}</p>
        </div>
        <div className="rounded-lg p-3 bg-primary-500/10 border border-primary-500/30">
          <p className="text-lg font-bold text-primary-300">~{total.gb_month_est.toFixed(2)} GB</p>
          <p className="text-[11px] text-gray-400">proyección al mes</p>
        </div>
      </div>

      <h3 className="text-sm font-semibold text-gray-300 mb-2">Detalle por cámara</h3>
      <div className="space-y-2">
        {usage.map(u => (
          <div key={u.camera_id} className="flex items-center justify-between rounded-lg p-3 bg-white/5 border border-white/10 text-sm">
            <span className="font-medium truncate mr-2">{u.name}</span>
            <div className="flex items-center gap-4 text-xs text-gray-400 shrink-0">
              <span>hoy: {u.events_today} eventos · {(u.bytes_today / 1e6).toFixed(1)} MB</span>
              <span className="hidden sm:inline">total: {u.events_total} eventos · {(u.bytes_total / 1e9).toFixed(2)} GB</span>
              {u.gb_month_est > 0 && <span className="text-primary-300">~{u.gb_month_est} GB/mes</span>}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
